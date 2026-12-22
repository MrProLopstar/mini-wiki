use arrow::array::{Array, AsArray};
use crossterm::{
    cursor::{Hide, MoveTo, Show},
    event::{self, Event, KeyCode, KeyEventKind, KeyModifiers},
    execute, queue,
    style::{Color, ResetColor, SetBackgroundColor, SetForegroundColor},
    terminal::{
        disable_raw_mode, enable_raw_mode, size, Clear, ClearType, EnterAlternateScreen,
        LeaveAlternateScreen,
    },
};
use bytes::Bytes;
use parquet::arrow::arrow_reader::ParquetRecordBatchReaderBuilder;
use rand::Rng;
use std::cell::RefCell;
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fmt::Write as _;
use std::io::{self, stdout, IsTerminal, Write as _};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Duration;
use unicode_width::{UnicodeWidthChar, UnicodeWidthStr};

#[cfg(feature = "embedded")]
mod embedded;

const MAX_WIDTH: usize = 120;
const MAX_DISPLAY_LINKS: usize = 45;

#[derive(Clone, Debug)]
pub struct Entity {
    pub id: u32,
    pub name: String,
    pub category: String,
    pub summary: String,
}

#[derive(Clone, Debug)]
pub struct Fact {
    pub property_id: u16,
    pub num_val: Option<f64>,
    pub str_val: Option<String>,
}

#[derive(Clone, Debug)]
pub struct Link {
    pub relation_id: u16,
    pub target_id: u32,
}

#[derive(Clone, Debug)]
pub struct RelInfo {
    pub fwd: String,
    pub rev: String,
    pub group: String,
}

#[derive(Clone, Debug)]
pub struct Schematic {
    pub title: String,
    pub kind: String,
    pub art: String,
    pub description: String,
    pub svg: String,
    pub dsl: String,
}

#[derive(Clone, Debug)]
pub struct ProcessStep {
    pub seq: u8,
    pub action: String,
    pub input: String,
    pub output: String,
    pub tool: String,
    pub temp: Option<f32>,
    pub instruction: String,
}

#[derive(Clone, Debug)]
pub struct TimelineEvent {
    pub year: i32,
    pub display: Option<String>,
}

enum Source {
    Dir(PathBuf),
    #[allow(dead_code)]
    Embedded,
}

impl Source {
    fn read(&self, name: &str) -> Option<Bytes> {
        match self {
            Source::Dir(dir) => std::fs::read(dir.join(name)).ok().map(Bytes::from),
            Source::Embedded => {
                #[cfg(feature = "embedded")]
                {
                    embedded::read(name)
                }
                #[cfg(not(feature = "embedded"))]
                {
                    None
                }
            }
        }
    }
}

pub struct WikiDb {
    pub entities: HashMap<u32, Entity>,
    pub all_ids: Vec<u32>,
    pub rich_ids: Vec<u32>,
    pub name_index: HashMap<String, u32>,
    pub all_names_sorted: Vec<(String, u32)>,
    pub facts: HashMap<u32, Vec<Fact>>,
    pub links: HashMap<u32, Vec<Link>>,
    pub incoming: HashMap<u32, Vec<Link>>,
    pub prop_names: HashMap<u16, (String, Option<String>)>,
    pub rel_names: HashMap<u16, RelInfo>,
    pub timeline: HashMap<u32, TimelineEvent>,
    pub timeline_sorted: Vec<(i32, u32)>,
    pub schematics: HashMap<u32, Schematic>,
    pub processes: HashMap<u32, Vec<ProcessStep>>,
    pub data_dir: PathBuf,
    pub embedded: bool,
}

impl WikiDb {
    pub fn load_from_dir<P: AsRef<Path>>(data_dir: P) -> Result<Self, Box<dyn std::error::Error>> {
        Self::load(Source::Dir(data_dir.as_ref().to_path_buf()))
    }

    #[cfg(feature = "embedded")]
    pub fn load_embedded() -> Result<Self, Box<dyn std::error::Error>> {
        Self::load(Source::Embedded)
    }

    fn load(source: Source) -> Result<Self, Box<dyn std::error::Error>> {
        let dir = match &source {
            Source::Dir(path) => path.clone(),
            Source::Embedded => PathBuf::from("."),
        };
        let embedded = matches!(source, Source::Embedded);

        // 1. Entities (id is int64 in the parquet schema)
        let ent_bytes = source
            .read("entities.parquet")
            .ok_or("Не найден entities.parquet")?;
        let ent_builder = ParquetRecordBatchReaderBuilder::try_new(ent_bytes)?;
        let mut ent_reader = ent_builder.with_batch_size(65536).build()?;

        let mut entities: HashMap<u32, Entity> = HashMap::with_capacity(500_000);
        let mut all_ids = Vec::with_capacity(500_000);
        let mut rich_ids = Vec::with_capacity(350_000);
        let mut name_index = HashMap::with_capacity(500_000);
        let mut all_names_sorted = Vec::with_capacity(500_000);

        while let Some(batch_res) = ent_reader.next() {
            let batch = batch_res?;
            let id_arr = batch
                .column(0)
                .as_primitive::<arrow::datatypes::Int64Type>();
            let name_arr = batch.column(1).as_string_opt::<i32>();
            let cat_arr = batch.column(2).as_string_opt::<i32>();
            let sum_arr = batch.column(3).as_string_opt::<i32>();

            for i in 0..batch.num_rows() {
                let id = id_arr.value(i) as u32;
                let name = name_arr
                    .and_then(|a| {
                        if a.is_valid(i) {
                            Some(a.value(i).to_string())
                        } else {
                            None
                        }
                    })
                    .unwrap_or_default();
                let category = cat_arr
                    .and_then(|a| {
                        if a.is_valid(i) {
                            Some(a.value(i).to_string())
                        } else {
                            None
                        }
                    })
                    .unwrap_or_default();
                let summary = sum_arr
                    .and_then(|a| {
                        if a.is_valid(i) {
                            Some(a.value(i).to_string())
                        } else {
                            None
                        }
                    })
                    .unwrap_or_default();

                let name_lower = name.to_lowercase();
                name_index.insert(name_lower.clone(), id);
                all_names_sorted.push((name_lower, id));
                all_ids.push(id);

                if summary.chars().count() >= 120 {
                    rich_ids.push(id);
                }

                entities.insert(
                    id,
                    Entity {
                        id,
                        name,
                        category,
                        summary,
                    },
                );
            }
        }
        all_names_sorted.sort_unstable_by(|a, b| a.0.cmp(&b.0));

        // 2. Properties
        let mut prop_names = HashMap::new();
        if let Some(prop_bytes) = source.read("properties.parquet") {
            if let Ok(builder) = ParquetRecordBatchReaderBuilder::try_new(prop_bytes) {
                if let Ok(mut reader) = builder.build() {
                    while let Some(Ok(batch)) = reader.next() {
                        let id_arr = batch
                            .column(0)
                            .as_primitive::<arrow::datatypes::UInt16Type>();
                        let name_arr = batch.column(1).as_string_opt::<i32>();
                        let unit_arr = batch.column(2).as_string_opt::<i32>();
                        for i in 0..batch.num_rows() {
                            let id = id_arr.value(i);
                            let name = name_arr
                                .and_then(|a| {
                                    if a.is_valid(i) {
                                        Some(a.value(i).to_string())
                                    } else {
                                        None
                                    }
                                })
                                .unwrap_or_else(|| format!("Свойство #{}", id));
                            let unit = unit_arr.and_then(|a| {
                                if a.is_valid(i) {
                                    Some(a.value(i).to_string())
                                } else {
                                    None
                                }
                            });
                            prop_names.insert(id, (name, unit));
                        }
                    }
                }
            }
        }

        // 3. Relation types
        let mut rel_names = HashMap::new();
        if let Some(rel_bytes) = source.read("relation_types.parquet") {
            if let Ok(builder) = ParquetRecordBatchReaderBuilder::try_new(rel_bytes) {
                if let Ok(mut reader) = builder.build() {
                    while let Some(Ok(batch)) = reader.next() {
                        let id_arr = batch
                            .column(0)
                            .as_primitive::<arrow::datatypes::UInt16Type>();
                        let group_arr = batch.column(2).as_string_opt::<i32>();
                        let fwd_arr = batch.column(3).as_string_opt::<i32>();
                        let rev_arr = batch.column(4).as_string_opt::<i32>();
                        for i in 0..batch.num_rows() {
                            let id = id_arr.value(i);
                            let group = group_arr
                                .and_then(|a| {
                                    if a.is_valid(i) {
                                        Some(a.value(i).to_string())
                                    } else {
                                        None
                                    }
                                })
                                .unwrap_or_default();
                            let fwd = fwd_arr
                                .and_then(|a| {
                                    if a.is_valid(i) {
                                        Some(a.value(i).to_string())
                                    } else {
                                        None
                                    }
                                })
                                .unwrap_or_else(|| "связан с".to_string());
                            let rev = rev_arr
                                .and_then(|a| {
                                    if a.is_valid(i) {
                                        Some(a.value(i).to_string())
                                    } else {
                                        None
                                    }
                                })
                                .unwrap_or_else(|| "связан с".to_string());
                            rel_names.insert(id, RelInfo { fwd, rev, group });
                        }
                    }
                }
            }
        }

        // 4. Facts
        let mut facts: HashMap<u32, Vec<Fact>> = HashMap::new();
        if let Some(facts_bytes) = source.read("facts.parquet") {
            if let Ok(builder) = ParquetRecordBatchReaderBuilder::try_new(facts_bytes) {
                if let Ok(mut reader) = builder.with_batch_size(131072).build() {
                    while let Some(Ok(batch)) = reader.next() {
                        let sub_arr = batch
                            .column(0)
                            .as_primitive::<arrow::datatypes::Int64Type>();
                        let prop_arr = batch
                            .column(1)
                            .as_primitive::<arrow::datatypes::Int64Type>();
                        let num_col = batch
                            .column(3)
                            .as_primitive_opt::<arrow::datatypes::Float64Type>();
                        let str_col = batch.column(4).as_string_opt::<i32>();

                        for i in 0..batch.num_rows() {
                            let sub_id = sub_arr.value(i) as u32;
                            let prop_id = prop_arr.value(i) as u16;
                            let num_val = num_col.and_then(|c| {
                                if c.is_valid(i) {
                                    Some(c.value(i))
                                } else {
                                    None
                                }
                            });
                            let str_val = str_col.and_then(|c| {
                                if c.is_valid(i) {
                                    Some(c.value(i).to_string())
                                } else {
                                    None
                                }
                            });

                            facts.entry(sub_id).or_default().push(Fact {
                                property_id: prop_id,
                                num_val,
                                str_val,
                            });
                        }
                    }
                }
            }
        }

        // 5. Links (forward + reverse index)
        let mut links: HashMap<u32, Vec<Link>> = HashMap::new();
        let mut incoming: HashMap<u32, Vec<Link>> = HashMap::new();
        if let Some(links_bytes) = source.read("links.parquet") {
            if let Ok(builder) = ParquetRecordBatchReaderBuilder::try_new(links_bytes) {
                if let Ok(mut reader) = builder.with_batch_size(131072).build() {
                    while let Some(Ok(batch)) = reader.next() {
                        let src_arr = batch
                            .column(0)
                            .as_primitive::<arrow::datatypes::Int64Type>();
                        let rel_arr = batch
                            .column(1)
                            .as_primitive::<arrow::datatypes::Int64Type>();
                        let tgt_arr = batch
                            .column(2)
                            .as_primitive::<arrow::datatypes::Int64Type>();

                        for i in 0..batch.num_rows() {
                            let src_id = src_arr.value(i) as u32;
                            let rel_id = rel_arr.value(i) as u16;
                            let tgt_id = tgt_arr.value(i) as u32;

                            links.entry(src_id).or_default().push(Link {
                                relation_id: rel_id,
                                target_id: tgt_id,
                            });
                            incoming.entry(tgt_id).or_default().push(Link {
                                relation_id: rel_id,
                                target_id: src_id,
                            });
                        }
                    }
                }
            }
        }

        // 6. Timeline
        let mut timeline: HashMap<u32, TimelineEvent> = HashMap::new();
        if let Some(t_bytes) = source.read("timeline.parquet") {
            if let Ok(builder) = ParquetRecordBatchReaderBuilder::try_new(t_bytes) {
                if let Ok(mut reader) = builder.build() {
                    while let Some(Ok(batch)) = reader.next() {
                        let id_arr = batch
                            .column(0)
                            .as_primitive::<arrow::datatypes::UInt32Type>();
                        let year_arr = batch
                            .column(1)
                            .as_primitive::<arrow::datatypes::Int32Type>();
                        let disp_arr = batch.column(3).as_string_opt::<i32>();
                        for i in 0..batch.num_rows() {
                            let id = id_arr.value(i);
                            let year = year_arr.value(i);
                            let display = disp_arr.and_then(|a| {
                                if a.is_valid(i) {
                                    Some(a.value(i).to_string())
                                } else {
                                    None
                                }
                            });
                            timeline.insert(id, TimelineEvent { year, display });
                        }
                    }
                }
            }
        }
        let mut timeline_sorted: Vec<(i32, u32)> =
            timeline.iter().map(|(id, ev)| (ev.year, *id)).collect();
        timeline_sorted.sort_unstable();

        // 7. Schematics
        let mut schematics: HashMap<u32, Schematic> = HashMap::new();
        if let Some(s_bytes) = source.read("schematics.parquet") {
            if let Ok(builder) = ParquetRecordBatchReaderBuilder::try_new(s_bytes) {
                if let Ok(mut reader) = builder.build() {
                    while let Some(Ok(batch)) = reader.next() {
                        let ent_arr = batch
                            .column(1)
                            .as_primitive::<arrow::datatypes::UInt32Type>();
                        let title_arr = batch.column(2).as_string_opt::<i32>();
                        let kind_arr = batch.column(3).as_string_opt::<i32>();
                        let art_arr = batch.column(4).as_string_opt::<i32>();
                        let desc_arr = batch.column(5).as_string_opt::<i32>();
                        let svg_arr = batch.column(6).as_string_opt::<i32>();
                        let dsl_arr = batch.column(7).as_string_opt::<i32>();
                        for i in 0..batch.num_rows() {
                            let id = ent_arr.value(i);
                            let campo =
                                |arr: Option<&arrow::array::StringArray>, idx: usize| -> String {
                                    arr.and_then(|a| {
                                        if a.is_valid(idx) {
                                            Some(a.value(idx).to_string())
                                        } else {
                                            None
                                        }
                                    })
                                    .unwrap_or_default()
                                };
                            schematics.insert(
                                id,
                                Schematic {
                                    title: campo(title_arr, i),
                                    kind: campo(kind_arr, i),
                                    art: campo(art_arr, i),
                                    description: campo(desc_arr, i),
                                    svg: campo(svg_arr, i),
                                    dsl: campo(dsl_arr, i),
                                },
                            );
                        }
                    }
                }
            }
        }

        // 8. Process steps
        let mut processes: HashMap<u32, Vec<ProcessStep>> = HashMap::new();
        if let Some(p_bytes) = source.read("process_steps.parquet") {
            if let Ok(builder) = ParquetRecordBatchReaderBuilder::try_new(p_bytes) {
                if let Ok(mut reader) = builder.build() {
                    while let Some(Ok(batch)) = reader.next() {
                        let pid_arr = batch
                            .column(0)
                            .as_primitive::<arrow::datatypes::UInt32Type>();
                        let seq_arr = batch
                            .column(1)
                            .as_primitive::<arrow::datatypes::UInt8Type>();
                        let action_arr = batch.column(2).as_string_opt::<i32>();
                        let input_arr = batch.column(3).as_string_opt::<i32>();
                        let output_arr = batch.column(4).as_string_opt::<i32>();
                        let tool_arr = batch.column(5).as_string_opt::<i32>();
                        let temp_arr = batch
                            .column(6)
                            .as_primitive_opt::<arrow::datatypes::Float32Type>();
                        let instr_arr = batch.column(7).as_string_opt::<i32>();
                        for i in 0..batch.num_rows() {
                            let pid = pid_arr.value(i);
                            let seq = seq_arr.value(i);
                            let campo =
                                |arr: Option<&arrow::array::StringArray>, idx: usize| -> String {
                                    arr.and_then(|a| {
                                        if a.is_valid(idx) {
                                            Some(a.value(idx).to_string())
                                        } else {
                                            None
                                        }
                                    })
                                    .unwrap_or_default()
                                };
                            let temp = temp_arr.and_then(|a| {
                                if a.is_valid(i) {
                                    Some(a.value(i))
                                } else {
                                    None
                                }
                            });
                            processes.entry(pid).or_default().push(ProcessStep {
                                seq,
                                action: campo(action_arr, i),
                                input: campo(input_arr, i),
                                output: campo(output_arr, i),
                                tool: campo(tool_arr, i),
                                temp,
                                instruction: campo(instr_arr, i),
                            });
                        }
                    }
                }
            }
        }
        for steps in processes.values_mut() {
            steps.sort_unstable_by_key(|s| s.seq);
        }

        Ok(WikiDb {
            entities,
            all_ids,
            rich_ids,
            name_index,
            all_names_sorted,
            facts,
            links,
            incoming,
            prop_names,
            rel_names,
            timeline,
            timeline_sorted,
            schematics,
            processes,
            data_dir: dir,
            embedded,
        })
    }

    pub fn search(&self, query: &str, limit: usize) -> Vec<u32> {
        let q_lower = query.trim().to_lowercase();
        if q_lower.is_empty() {
            return Vec::new();
        }

        let mut results = Vec::new();

        // 1. Exact match
        if let Some(&exact_id) = self.name_index.get(&q_lower) {
            results.push(exact_id);
        }

        // 2. Prefix match via binary search
        let idx = match self
            .all_names_sorted
            .binary_search_by(|(name, _)| name.as_str().cmp(&q_lower))
        {
            Ok(i) => i,
            Err(i) => i,
        };

        for (name, id) in &self.all_names_sorted[idx..] {
            if results.len() >= limit {
                break;
            }
            if name.starts_with(&q_lower) {
                if !results.contains(id) {
                    results.push(*id);
                }
            } else {
                break;
            }
        }

        // 3. Substring match if under limit
        if results.len() < limit && q_lower.chars().count() >= 2 {
            for (name, id) in &self.all_names_sorted {
                if results.len() >= limit {
                    break;
                }
                if name.contains(&q_lower) && !results.contains(id) {
                    results.push(*id);
                }
            }
        }

        results
    }

    pub fn random_id(&self) -> u32 {
        let pool = if !self.rich_ids.is_empty() {
            &self.rich_ids
        } else {
            &self.all_ids
        };
        if pool.is_empty() {
            return 1;
        }
        let mut rng = rand::thread_rng();
        let idx = rng.gen_range(0..pool.len());
        pool[idx]
    }
}

// ---------------------------------------------------------------------------
// Small formatting helpers
// ---------------------------------------------------------------------------

fn display_width(text: &str) -> usize {
    UnicodeWidthStr::width(text)
}

fn truncate_to_width(text: &str, max_width: usize) -> String {
    if max_width == 0 {
        return String::new();
    }
    let mut out = String::new();
    let mut used = 0usize;
    for ch in text.chars() {
        let w = UnicodeWidthChar::width(ch).unwrap_or(0);
        if used + w > max_width {
            break;
        }
        out.push(ch);
        used += w;
    }
    out
}

fn search_snippet(text: &str, terms: &[&str], width: usize) -> String {
    let low = text.to_lowercase();
    let pos = terms.iter().filter_map(|term| low.find(term)).min();
    let chars: Vec<char> = text.chars().collect();
    let char_pos = match pos {
        Some(byte_pos) => low[..byte_pos].chars().count(),
        None => 0,
    };
    let start = char_pos.saturating_sub(width / 3);
    let end = (start + width).min(chars.len());
    let mut snippet: String = chars[start..end].iter().collect();
    snippet = snippet.replace(['\n', '\r'], " ");
    if start > 0 {
        snippet = format!("…{}", snippet);
    }
    if end < chars.len() {
        snippet.push('…');
    }
    snippet
}

fn truncate_display(text: &str, max_width: usize) -> String {
    if display_width(text) <= max_width {
        return text.to_string();
    }
    if max_width <= 1 {
        return truncate_to_width(text, max_width);
    }
    let mut out = truncate_to_width(text, max_width - 1);
    out.push('…');
    out
}

fn pad_display(text: &str, width: usize) -> String {
    let w = display_width(text);
    if w >= width {
        text.to_string()
    } else {
        format!("{}{}", text, " ".repeat(width - w))
    }
}

fn fmt_unsigned(n: u64) -> String {
    let raw = n.to_string();
    let mut out = String::new();
    let mut count = 0;
    let mut parts: Vec<char> = raw.chars().collect();
    parts.reverse();
    for ch in parts {
        if count > 0 && count % 3 == 0 {
            out.push(' ');
        }
        out.push(ch);
        count += 1;
    }
    out.chars().rev().collect()
}

fn fmt_int(n: i64) -> String {
    if n < 0 {
        format!("-{}", fmt_unsigned(n.unsigned_abs()))
    } else {
        fmt_unsigned(n as u64)
    }
}

fn fmt_num(n: usize) -> String {
    fmt_unsigned(n as u64)
}

fn year_label(year: i32) -> String {
    if year > 0 {
        format!("{} г.", year)
    } else if year < 0 {
        format!("{} г. до н.э.", -year)
    } else {
        "0 г.".to_string()
    }
}

fn format_fact_value(fact: &Fact) -> String {
    if let Some(s) = &fact.str_val {
        if !s.trim().is_empty() {
            return s.trim().to_string();
        }
    }
    if let Some(n) = fact.num_val {
        if (n - n.round()).abs() < 1e-9 && n.abs() < 9.0e15 {
            fmt_int(n as i64)
        } else {
            let s = format!("{:.3}", n);
            s.trim_end_matches('0').trim_end_matches('.').to_string()
        }
    } else {
        "—".to_string()
    }
}

fn clean_rel_label(label: &str) -> String {
    let mut out = String::new();
    for ch in label.chars() {
        let keep = ch.is_alphanumeric()
            || ch.is_whitespace()
            || matches!(
                ch,
                '/' | '-' | '–' | '—' | '«' | '»' | '(' | ')' | ',' | '.' | ':' | ';'
            );
        if keep {
            out.push(ch);
        }
    }
    let cleaned = out.split_whitespace().collect::<Vec<_>>().join(" ");
    if cleaned.is_empty() {
        "связан с".to_string()
    } else {
        cleaned
    }
}

fn is_generic_category(category: &str) -> bool {
    matches!(
        category,
        "Общие знания"
            | "Энциклопедическая статья"
            | "Связанная сущность"
            | "Понятие"
            | "Термин"
            | ""
    )
}

fn wrap_text(text: &str, max_width: usize) -> Vec<String> {
    let mut lines = Vec::new();
    for paragraph in text.split('\n') {
        let trimmed = paragraph.trim();
        if trimmed.is_empty() {
            lines.push(String::new());
            continue;
        }
        let words: Vec<&str> = trimmed.split_whitespace().collect();
        let mut current_line = String::new();
        let mut current_len = 0;

        for word in words {
            let word_len = display_width(word);
            if current_line.is_empty() {
                current_line.push_str(word);
                current_len = word_len;
            } else if current_len + 1 + word_len <= max_width {
                current_line.push(' ');
                current_line.push_str(word);
                current_len += 1 + word_len;
            } else {
                lines.push(current_line);
                current_line = word.to_string();
                current_len = word_len;
            }
        }
        if !current_line.is_empty() {
            lines.push(current_line);
        }
    }
    lines
}

fn strip_ansi(text: &str) -> String {
    let mut out = String::new();
    let mut chars = text.chars().peekable();
    while let Some(c) = chars.next() {
        if c == '\u{1b}' {
            if chars.peek() == Some(&'[') {
                chars.next();
                while let Some(n) = chars.next() {
                    if n.is_ascii_alphabetic() {
                        break;
                    }
                }
            }
        } else {
            out.push(c);
        }
    }
    out
}

// ---------------------------------------------------------------------------
// Styled lines and terminal drawing
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq)]
struct Span {
    text: String,
    fg: Color,
    bg: Option<Color>,
}

#[derive(Clone, Debug, PartialEq)]
struct RenderLine {
    spans: Vec<Span>,
}

impl RenderLine {
    fn plain(text: impl Into<String>, fg: Color) -> Self {
        Self {
            spans: vec![Span {
                text: text.into(),
                fg,
                bg: None,
            }],
        }
    }

    fn colored(parts: Vec<(String, Color)>) -> Self {
        Self {
            spans: parts
                .into_iter()
                .map(|(text, fg)| Span { text, fg, bg: None })
                .collect(),
        }
    }

    fn highlighted(text: impl Into<String>, fg: Color, bg: Color) -> Self {
        Self {
            spans: vec![Span {
                text: text.into(),
                fg,
                bg: Some(bg),
            }],
        }
    }
}

fn ansi_color(code: u16) -> Option<Color> {
    Some(match code {
        30 => Color::Black,
        31 => Color::DarkRed,
        32 => Color::DarkGreen,
        33 => Color::DarkYellow,
        34 => Color::DarkBlue,
        35 => Color::DarkMagenta,
        36 => Color::DarkCyan,
        37 => Color::Grey,
        90 => Color::DarkGrey,
        91 => Color::Red,
        92 => Color::Green,
        93 => Color::Yellow,
        94 => Color::Blue,
        95 => Color::Magenta,
        96 => Color::Cyan,
        97 => Color::White,
        _ => return None,
    })
}

fn ansi_line(text: &str, default_fg: Color) -> RenderLine {
    let mut spans: Vec<Span> = Vec::new();
    let mut fg = default_fg;
    let mut buf = String::new();
    let mut chars = text.chars().peekable();

    while let Some(c) = chars.next() {
        if c == '\u{1b}' {
            if !buf.is_empty() {
                spans.push(Span {
                    text: std::mem::take(&mut buf),
                    fg,
                    bg: None,
                });
            }
            if chars.peek() == Some(&'[') {
                chars.next();
                let mut params = String::new();
                while let Some(n) = chars.next() {
                    if n.is_ascii_alphabetic() {
                        break;
                    }
                    params.push(n);
                }
                for part in params.split(';') {
                    let code = part.trim().parse::<u16>().unwrap_or(0);
                    if code == 0 {
                        fg = default_fg;
                    } else if let Some(color) = ansi_color(code) {
                        fg = color;
                    }
                }
            }
        } else {
            buf.push(c);
        }
    }
    if !buf.is_empty() {
        spans.push(Span {
            text: buf,
            fg,
            bg: None,
        });
    }
    if spans.is_empty() {
        spans.push(Span {
            text: String::new(),
            fg: default_fg,
            bg: None,
        });
    }
    RenderLine { spans }
}

thread_local! {
    static FRAME_CACHE: RefCell<Vec<Option<RenderLine>>> = RefCell::new(Vec::new());
}

fn reset_frame_cache(rows: usize) {
    FRAME_CACHE.with(|cache| {
        *cache.borrow_mut() = vec![None; rows];
    });
}

fn clear_row<W: io::Write>(out: &mut W, row: u16) -> io::Result<()> {
    let already_blank = FRAME_CACHE.with(|cache| {
        cache
            .borrow()
            .get(row as usize)
            .map(|slot| slot.is_none())
            .unwrap_or(false)
    });
    if already_blank {
        return Ok(());
    }
    queue!(out, MoveTo(0, row), Clear(ClearType::CurrentLine))?;
    FRAME_CACHE.with(|cache| {
        if let Some(slot) = cache.borrow_mut().get_mut(row as usize) {
            *slot = None;
        }
    });
    Ok(())
}

fn draw_line<W: io::Write>(out: &mut W, row: u16, width: usize, line: &RenderLine) -> io::Result<()> {
    let unchanged = FRAME_CACHE.with(|cache| {
        cache
            .borrow()
            .get(row as usize)
            .map(|slot| slot.as_ref() == Some(line))
            .unwrap_or(false)
    });
    if unchanged {
        return Ok(());
    }

    queue!(out, MoveTo(0, row), Clear(ClearType::CurrentLine))?;
    let mut used = 0usize;
    for span in &line.spans {
        if used >= width {
            break;
        }
        queue!(out, SetForegroundColor(span.fg))?;
        match span.bg {
            Some(bg) => queue!(out, SetBackgroundColor(bg))?,
            None => queue!(out, SetBackgroundColor(Color::Reset))?,
        }
        let text = truncate_to_width(&span.text, width.saturating_sub(used));
        used += display_width(&text);
        write!(out, "{}", text)?;
    }
    if let Some(bg) = line.spans.last().and_then(|s| s.bg) {
        queue!(out, SetBackgroundColor(bg))?;
        while used < width {
            write!(out, " ")?;
            used += 1;
        }
    }
    queue!(out, ResetColor)?;

    FRAME_CACHE.with(|cache| {
        if let Some(slot) = cache.borrow_mut().get_mut(row as usize) {
            *slot = Some(line.clone());
        }
    });
    Ok(())
}

fn draw_viewport<W: io::Write>(
    out: &mut W,
    lines: &[RenderLine],
    top: u16,
    height: usize,
    width: usize,
    scroll: usize,
) -> io::Result<()> {
    for i in 0..height {
        let row = top.saturating_add(i as u16);
        match lines.get(scroll + i) {
            Some(line) => draw_line(out, row, width, line)?,
            None => {
                clear_row(out, row)?;
            }
        }
    }
    Ok(())
}

// ---------------------------------------------------------------------------
// Link helpers and shared view builders
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug)]
struct LinkRef {
    target_id: u32,
    relation_id: u16,
    incoming: bool,
}

fn display_links(db: &WikiDb, id: u32) -> Vec<LinkRef> {
    let mut seen: HashSet<u32> = HashSet::new();
    let mut out: Vec<LinkRef> = Vec::new();

    if let Some(ls) = db.links.get(&id) {
        for l in ls {
            if seen.insert(l.target_id) {
                out.push(LinkRef {
                    target_id: l.target_id,
                    relation_id: l.relation_id,
                    incoming: false,
                });
                if out.len() >= MAX_DISPLAY_LINKS {
                    return out;
                }
            }
        }
    }
    if let Some(ls) = db.incoming.get(&id) {
        for l in ls {
            if seen.insert(l.target_id) {
                out.push(LinkRef {
                    target_id: l.target_id,
                    relation_id: l.relation_id,
                    incoming: true,
                });
                if out.len() >= MAX_DISPLAY_LINKS {
                    return out;
                }
            }
        }
    }
    out
}

fn total_link_count(db: &WikiDb, id: u32) -> usize {
    db.links.get(&id).map(Vec::len).unwrap_or(0) + db.incoming.get(&id).map(Vec::len).unwrap_or(0)
}

fn link_label(db: &WikiDb, link: &LinkRef) -> String {
    let raw = db
        .rel_names
        .get(&link.relation_id)
        .map(|r| {
            if link.incoming {
                r.rev.clone()
            } else {
                r.fwd.clone()
            }
        })
        .unwrap_or_else(|| "связан с".to_string());
    let label = clean_rel_label(&raw);
    if link.incoming {
        format!("← {}", label)
    } else {
        label
    }
}

fn fact_priority(property_id: u16) -> u8 {
    match property_id {
        12 | 13 => 0,
        24 | 14 => 1,
        22 | 25 | 18 => 2,
        1 | 20 | 21 => 3,
        _ => 4,
    }
}

fn sorted_facts<'a>(db: &'a WikiDb, id: u32) -> Vec<&'a Fact> {
    let mut facts: Vec<&Fact> = db
        .facts
        .get(&id)
        .map(|v| v.iter().collect())
        .unwrap_or_default();
    facts.sort_by_key(|f| (fact_priority(f.property_id), f.property_id));
    facts
}

fn is_chem_category(category: &str) -> bool {
    let lower = category.to_lowercase();
    [
        "хим",
        "фарм",
        "лекарств",
        "веществ",
        "кислот",
        "нпвп",
        "соединени",
        "молекул",
    ]
    .iter()
    .any(|word| lower.contains(word))
}

fn fact_label_unit(db: &WikiDb, entity: &Entity, fact: &Fact) -> (String, Option<String>) {
    let (mut prop, mut unit) = db
        .prop_names
        .get(&fact.property_id)
        .cloned()
        .unwrap_or_else(|| (format!("Свойство #{}", fact.property_id), None));
    if fact.property_id == 15 && is_chem_category(&entity.category) {
        prop = "Молярная масса".to_string();
        unit = Some("г/моль".to_string());
    }
    (prop, unit)
}

struct ArticleView {
    lines: Vec<RenderLine>,
    link_rows: Vec<usize>,
}

fn build_article_lines(db: &WikiDb, id: u32, selected_link: usize, width: usize) -> ArticleView {
    let entity = match db.entities.get(&id) {
        Some(e) => e,
        None => {
            return ArticleView {
                lines: vec![RenderLine::plain(
                    format!("Статья #{} не найдена.", id),
                    Color::Red,
                )],
                link_rows: Vec::new(),
            };
        }
    };

    let text_width = width.saturating_sub(4).max(20);
    let mut lines: Vec<RenderLine> = Vec::new();
    let mut link_rows: Vec<usize> = Vec::new();

    let border = format!("  {}", "═".repeat(text_width));
    lines.push(RenderLine::plain(border.clone(), Color::Cyan));

    let year_part = db
        .timeline
        .get(&id)
        .map(|t| format!(", {}", year_label(t.year)))
        .unwrap_or_default();
    lines.push(RenderLine::colored(vec![
        ("  ".to_string(), Color::White),
        (entity.name.clone(), Color::White),
        (
            format!("  ({}{})", entity.category, year_part),
            Color::DarkCyan,
        ),
        (format!(" [#{}]", entity.id), Color::DarkGrey),
    ]));
    lines.push(RenderLine::plain(border, Color::Cyan));
    lines.push(RenderLine::plain("", Color::White));

    if entity.summary.trim().is_empty() {
        lines.push(RenderLine::plain(
            "  Описание отсутствует.",
            Color::DarkGrey,
        ));
    } else {
        for paragraph in wrap_text(entity.summary.trim(), text_width) {
            lines.push(RenderLine::plain(
                if paragraph.is_empty() {
                    String::new()
                } else {
                    format!("  {}", paragraph)
                },
                Color::White,
            ));
        }
    }
    lines.push(RenderLine::plain("", Color::White));

    let facts = sorted_facts(db, id);
    if !facts.is_empty() {
        lines.push(RenderLine::plain("  Параметры:", Color::Yellow));
        for fact in facts.iter().take(12) {
            let (prop, unit) = fact_label_unit(db, entity, fact);
            let value = format_fact_value(fact);
            let unit_str = if fact
                .str_val
                .as_deref()
                .map(str::trim)
                .unwrap_or("")
                .is_empty()
            {
                unit.map(|u| format!(" {}", u)).unwrap_or_default()
            } else {
                String::new()
            };
            let label = pad_display(&truncate_display(&prop, 24), 24);
            lines.push(RenderLine::colored(vec![
                (format!("    {} : ", label), Color::DarkCyan),
                (value, Color::White),
                (unit_str, Color::DarkGrey),
            ]));
        }
        if facts.len() > 12 {
            lines.push(RenderLine::plain(
                format!("    … ещё {} параметров", facts.len() - 12),
                Color::DarkGrey,
            ));
        }
        lines.push(RenderLine::plain("", Color::White));
    }

    let mut available: Vec<&str> = Vec::new();
    if db.schematics.contains_key(&id) {
        available.push("[S] схема");
    }
    if db.timeline.contains_key(&id) {
        available.push("[T] хронология");
    }
    if db.processes.contains_key(&id) {
        available.push("[P] техпроцесс");
    }
    if !available.is_empty() {
        lines.push(RenderLine::colored(vec![
            ("  Доступно: ".to_string(), Color::DarkGrey),
            (available.join(" · "), Color::DarkCyan),
        ]));
        lines.push(RenderLine::plain("", Color::White));
    }

    let links = display_links(db, id);
    let total_links = total_link_count(db, id);
    if links.is_empty() {
        lines.push(RenderLine::plain(
            "  Связи с другими статьями не найдены.",
            Color::DarkGrey,
        ));
    } else {
        lines.push(RenderLine::plain(
            format!("  Связанные статьи ({}):", total_links),
            Color::Yellow,
        ));
        let mut incoming_header = false;
        for (i, link) in links.iter().enumerate() {
            if link.incoming && !incoming_header {
                lines.push(RenderLine::plain("  Входящие связи:", Color::Blue));
                incoming_header = true;
            }
            let (name, category) = db
                .entities
                .get(&link.target_id)
                .map(|e| (e.name.as_str(), e.category.as_str()))
                .unwrap_or(("Неизвестная статья", "Объект"));
            let label = link_label(db, link);
            let cat_part = if is_generic_category(category) {
                String::new()
            } else {
                format!(" — {}", category)
            };

            let line = if i == selected_link {
                RenderLine::highlighted(
                    format!("  ▶ [{:2}] {} ({}){} ", i + 1, name, label, cat_part),
                    Color::Black,
                    Color::Yellow,
                )
            } else {
                RenderLine::colored(vec![
                    (format!("    [{:2}] ", i + 1), Color::Yellow),
                    (name.to_string(), Color::White),
                    (format!(" ({})", label), Color::DarkCyan),
                    (cat_part, Color::DarkGrey),
                ])
            };
            link_rows.push(lines.len());
            lines.push(line);
        }
        if total_links > links.len() {
            lines.push(RenderLine::plain(
                format!(
                    "  … показаны первые {} из {} связей",
                    links.len(),
                    total_links
                ),
                Color::DarkGrey,
            ));
        }
    }

    ArticleView { lines, link_rows }
}

fn build_schematic_lines(db: &WikiDb, id: u32, show_dsl: bool, width: usize) -> Vec<RenderLine> {
    let text_width = width.saturating_sub(4).max(20);
    let schematic = match db.schematics.get(&id) {
        Some(s) => s,
        None => {
            return vec![RenderLine::plain(
                "Для этой статьи схема пока не добавлена.",
                Color::Red,
            )]
        }
    };

    let border = format!("  {}", "═".repeat(text_width));
    let mut lines = Vec::new();
    lines.push(RenderLine::plain(border.clone(), Color::Cyan));
    lines.push(RenderLine::colored(vec![
        ("  ".to_string(), Color::White),
        (schematic.title.clone(), Color::White),
        (format!("  ({})", schematic.kind), Color::DarkCyan),
    ]));
    lines.push(RenderLine::plain(border, Color::Cyan));
    lines.push(RenderLine::plain("", Color::White));

    for raw in schematic.art.lines() {
        if raw.trim().is_empty() {
            lines.push(RenderLine::plain("", Color::White));
        } else {
            lines.push(ansi_line(raw, Color::Green));
        }
    }
    lines.push(RenderLine::plain("", Color::White));

    if !schematic.description.trim().is_empty() {
        lines.push(RenderLine::plain("  Пояснение:", Color::Yellow));
        for paragraph in wrap_text(schematic.description.trim(), text_width) {
            lines.push(RenderLine::plain(
                if paragraph.is_empty() {
                    String::new()
                } else {
                    format!("  {}", paragraph)
                },
                Color::White,
            ));
        }
    }

    if show_dsl {
        if schematic.dsl.trim().is_empty() {
            lines.push(RenderLine::plain("", Color::White));
            lines.push(RenderLine::plain(
                "  Для этой схемы векторный DSL не задан.",
                Color::DarkGrey,
            ));
        } else {
            lines.push(RenderLine::plain("", Color::White));
            lines.push(RenderLine::plain("  Векторный DSL:", Color::Yellow));
            for paragraph in wrap_text(schematic.dsl.trim(), text_width) {
                lines.push(RenderLine::plain(
                    if paragraph.is_empty() {
                        String::new()
                    } else {
                        format!("  {}", paragraph)
                    },
                    Color::Yellow,
                ));
            }
        }
    }

    lines
}

fn build_process_lines(db: &WikiDb, id: u32, width: usize) -> Vec<RenderLine> {
    let text_width = width.saturating_sub(6).max(20);
    let steps = match db.processes.get(&id) {
        Some(s) if !s.is_empty() => s,
        _ => {
            return vec![RenderLine::plain(
                "Для этой статьи техпроцесс пока не описан.",
                Color::Red,
            )]
        }
    };

    let title = db
        .entities
        .get(&id)
        .map(|e| e.name.as_str())
        .unwrap_or("Технологический процесс");
    let border = format!("  {}", "═".repeat(width.saturating_sub(4).max(20)));

    let mut lines = Vec::new();
    lines.push(RenderLine::plain(border.clone(), Color::Cyan));
    lines.push(RenderLine::colored(vec![
        ("  Техпроцесс: ".to_string(), Color::DarkGrey),
        (title.to_string(), Color::White),
    ]));
    lines.push(RenderLine::plain(border, Color::Cyan));
    lines.push(RenderLine::plain("", Color::White));

    for step in steps {
        let temp = step
            .temp
            .map(|t| format!("  ({:.0} °C)", t))
            .unwrap_or_default();
        lines.push(RenderLine::colored(vec![
            (format!("  {}. ", step.seq), Color::Yellow),
            (step.action.clone(), Color::White),
            (temp, Color::Red),
        ]));

        let flow = format!("Вход: {}  →  Выход: {}", step.input, step.output);
        for line in wrap_text(&flow, text_width) {
            lines.push(RenderLine::colored(vec![
                ("      ".to_string(), Color::White),
                (line, Color::DarkCyan),
            ]));
        }
        if !step.tool.trim().is_empty() {
            for line in wrap_text(&format!("Оборудование: {}", step.tool), text_width) {
                lines.push(RenderLine::colored(vec![
                    ("      ".to_string(), Color::White),
                    (line, Color::Grey),
                ]));
            }
        }
        if !step.instruction.trim().is_empty() {
            for line in wrap_text(&format!("▸ {}", step.instruction), text_width) {
                lines.push(RenderLine::colored(vec![
                    ("      ".to_string(), Color::White),
                    (line, Color::Green),
                ]));
            }
        }
        lines.push(RenderLine::plain("", Color::White));
    }

    lines
}

#[derive(Clone, Debug)]
struct TimelineEntry {
    id: u32,
    year: i32,
}

fn make_timeline_entries(db: &WikiDb, id: u32) -> Option<(Vec<TimelineEntry>, usize)> {
    let current = db.timeline.get(&id)?;

    let (found, pos) = match db
        .timeline_sorted
        .binary_search_by(|(year, entity_id)| year.cmp(&current.year).then(entity_id.cmp(&id)))
    {
        Ok(p) => (true, p),
        Err(p) => (false, p),
    };

    let mut before: Vec<TimelineEntry> = Vec::new();
    let mut i = pos;
    while i > 0 && before.len() < 6 {
        i -= 1;
        let (year, entity_id) = db.timeline_sorted[i];
        if entity_id != id {
            before.push(TimelineEntry {
                id: entity_id,
                year,
            });
        }
    }
    before.reverse();

    let mut after: Vec<TimelineEntry> = Vec::new();
    let mut j = if found { pos + 1 } else { pos };
    while j < db.timeline_sorted.len() && after.len() < 6 {
        let (year, entity_id) = db.timeline_sorted[j];
        j += 1;
        if entity_id != id {
            after.push(TimelineEntry {
                id: entity_id,
                year,
            });
        }
    }

    let current_pos = before.len();
    before.extend(after);
    Some((before, current_pos))
}

fn build_timeline_lines(
    db: &WikiDb,
    id: u32,
    entries: &[TimelineEntry],
    current_pos: usize,
    selected: usize,
    width: usize,
) -> Vec<RenderLine> {
    let text_width = width.saturating_sub(4).max(20);
    let border = format!("  {}", "═".repeat(text_width));
    let mut lines = Vec::new();

    lines.push(RenderLine::plain(border.clone(), Color::Cyan));
    lines.push(RenderLine::colored(vec![
        ("  ХРОНОЛОГИЯ".to_string(), Color::White),
        (
            "  соседние события в базе знаний".to_string(),
            Color::DarkGrey,
        ),
    ]));
    lines.push(RenderLine::plain(border, Color::Cyan));
    lines.push(RenderLine::plain("", Color::White));

    let current_name = db
        .entities
        .get(&id)
        .map(|e| e.name.clone())
        .unwrap_or_else(|| format!("Статья #{}", id));
    let current_year = db.timeline.get(&id).map(|t| t.year).unwrap_or_default();

    for (i, entry) in entries.iter().enumerate() {
        if i == current_pos {
            lines.push(RenderLine::colored(vec![
                ("  ──► ".to_string(), Color::Yellow),
                (format!("{:>14}", year_label(current_year)), Color::Yellow),
                (" : [ ТЕКУЩАЯ СТАТЬЯ ] ".to_string(), Color::Yellow),
                (current_name.clone(), Color::White),
            ]));
        }

        let (name, category) = db
            .entities
            .get(&entry.id)
            .map(|e| (e.name.as_str(), e.category.as_str()))
            .unwrap_or(("Неизвестная статья", "Объект"));
        let year = year_label(entry.year);
        let cat_part = if is_generic_category(category) {
            String::new()
        } else {
            format!(" ({})", category)
        };

        if i == selected {
            lines.push(RenderLine::highlighted(
                format!("  {:>14} : {}{} ", year, name, cat_part),
                Color::Black,
                Color::Yellow,
            ));
        } else {
            lines.push(RenderLine::colored(vec![
                (format!("  {:>14}", year), Color::Cyan),
                (" : ".to_string(), Color::DarkGrey),
                (name.to_string(), Color::White),
                (cat_part, Color::DarkGrey),
            ]));
        }
    }

    if current_pos >= entries.len() {
        lines.push(RenderLine::colored(vec![
            ("  ──► ".to_string(), Color::Yellow),
            (format!("{:>14}", year_label(current_year)), Color::Yellow),
            (" : [ ТЕКУЩАЯ СТАТЬЯ ] ".to_string(), Color::Yellow),
            (current_name, Color::White),
        ]));
    }

    if entries.is_empty() {
        lines.push(RenderLine::plain(
            "  В базе нет других датированных событий рядом.",
            Color::DarkGrey,
        ));
    }

    lines
}

// ---------------------------------------------------------------------------
// Help screen
// ---------------------------------------------------------------------------

fn push_help_paragraph(
    lines: &mut Vec<RenderLine>,
    text: &str,
    color: Color,
    text_width: usize,
) {
    for part in wrap_text(text, text_width) {
        if part.is_empty() {
            lines.push(RenderLine::plain("", Color::White));
        } else {
            lines.push(RenderLine::plain(format!("  {}", part), color));
        }
    }
}

fn push_help_section(lines: &mut Vec<RenderLine>, title: &str) {
    lines.push(RenderLine::plain("", Color::White));
    lines.push(RenderLine::plain(format!("  {}", title), Color::Yellow));
}

fn push_help_item(lines: &mut Vec<RenderLine>, key: &str, description: &str, text_width: usize) {
    let key_part = format!("    {} — ", key);
    let key_width = display_width(&key_part);
    if key_width + 12 <= text_width {
        let desc_width = text_width - key_width;
        let indent = " ".repeat(key_width);
        for (i, part) in wrap_text(description, desc_width).into_iter().enumerate() {
            if i == 0 {
                lines.push(RenderLine::colored(vec![
                    (key_part.clone(), Color::Yellow),
                    (part, Color::White),
                ]));
            } else {
                lines.push(RenderLine::plain(format!("{}{}", indent, part), Color::White));
            }
        }
    } else {
        let body = format!("{} — {}", key, description);
        for (i, part) in wrap_text(&body, text_width.saturating_sub(4).max(12))
            .into_iter()
            .enumerate()
        {
            if i == 0 {
                lines.push(RenderLine::plain(format!("    {}", part), Color::White));
            } else {
                lines.push(RenderLine::plain(format!("      {}", part), Color::White));
            }
        }
    }
}

fn build_help_lines_for(
    articles: usize,
    schematics: usize,
    processes: usize,
    width: usize,
) -> Vec<RenderLine> {
    let text_width = width.saturating_sub(4).max(20);
    let border = format!("  {}", "═".repeat(text_width));
    let mut lines = Vec::new();

    lines.push(RenderLine::plain(border.clone(), Color::Cyan));
    lines.push(RenderLine::plain(
        "  mini-wiki — офлайн-энциклопедия в терминале",
        Color::White,
    ));
    lines.push(RenderLine::colored(vec![
        ("  Версия: ".to_string(), Color::DarkGrey),
        (env!("CARGO_PKG_VERSION").to_string(), Color::Green),
    ]));
    push_help_paragraph(
        &mut lines,
        &format!(
            "Статей: {} · схем: {} · техпроцессов: {}",
            fmt_num(articles),
            fmt_num(schematics),
            fmt_num(processes)
        ),
        Color::White,
        text_width,
    );
    lines.push(RenderLine::plain(border, Color::Cyan));

    push_help_section(&mut lines, "НАЗНАЧЕНИЕ");
    push_help_paragraph(
        &mut lines,
        "Офлайн-энциклопедия в терминале: статьи со связями и фактами, векторные схемы, \
         хронология событий и пошаговые техпроцессы. Работает без интернета.",
        Color::White,
        text_width,
    );

    push_help_section(&mut lines, "РАСКЛАДКА КЛАВИАТУРЫ");
    push_help_paragraph(
        &mut lines,
        "Команды работают в латинской и русской раскладке: Р = H, Й = Q, Ы = S, Е = T, \
         З = P, Ц = W, К = R, В = D. В режиме поиска символы вводятся как обычно.",
        Color::White,
        text_width,
    );

    push_help_section(&mut lines, "СТАТЬЯ");
    push_help_item(&mut lines, "↑ / ↓", "выбрать ссылку", text_width);
    push_help_item(&mut lines, "Enter", "открыть выбранную ссылку", text_width);
    push_help_item(
        &mut lines,
        "1…999, затем Enter",
        "открыть ссылку по номеру (Backspace — стереть номер)",
        text_width,
    );
    push_help_item(
        &mut lines,
        "← / Esc",
        "назад, к предыдущей статье",
        text_width,
    );
    push_help_item(&mut lines, "PgUp / PgDn", "прокрутка на 8 строк", text_width);
    push_help_item(
        &mut lines,
        "Home / End",
        "начало / конец статьи",
        text_width,
    );
    push_help_item(
        &mut lines,
        "/ (также ? . ,)",
        "поиск по базе знаний",
        text_width,
    );
    push_help_item(&mut lines, "R", "случайная статья", text_width);
    push_help_item(
        &mut lines,
        "S",
        "схема статьи (если добавлена)",
        text_width,
    );
    push_help_item(
        &mut lines,
        "T",
        "хронология (если есть датировка)",
        text_width,
    );
    push_help_item(
        &mut lines,
        "P",
        "техпроцесс (если описан)",
        text_width,
    );
    push_help_item(
        &mut lines,
        "W",
        "открыть статью в браузере (HTML)",
        text_width,
    );
    push_help_item(&mut lines, "H / F1", "эта справка", text_width);
    push_help_item(&mut lines, "Q", "выход", text_width);

    push_help_section(&mut lines, "ПОИСК");
    push_help_item(
        &mut lines,
        "ввод текста",
        "мгновенный поиск по названиям статей",
        text_width,
    );
    push_help_item(&mut lines, "↑ / ↓", "выбрать результат", text_width);
    push_help_item(
        &mut lines,
        "PgUp / PgDn",
        "выбрать на 5 результатов выше / ниже",
        text_width,
    );
    push_help_item(
        &mut lines,
        "Enter",
        "открыть выбранную статью",
        text_width,
    );
    push_help_item(&mut lines, "Backspace", "удалить символ", text_width);
    push_help_item(&mut lines, "Ctrl+U", "очистить запрос", text_width);
    push_help_item(
        &mut lines,
        "Esc",
        "отмена и возврат к статье",
        text_width,
    );

    push_help_section(&mut lines, "СХЕМА");
    push_help_item(
        &mut lines,
        "↑ / ↓, PgUp / PgDn, Home / End",
        "прокрутка",
        text_width,
    );
    push_help_item(
        &mut lines,
        "D",
        "переключить схему / векторный DSL",
        text_width,
    );
    push_help_item(
        &mut lines,
        "W",
        "открыть статью в браузере (HTML)",
        text_width,
    );
    push_help_item(&mut lines, "Esc / ←", "назад", text_width);
    push_help_item(&mut lines, "Q", "выход", text_width);

    push_help_section(&mut lines, "ХРОНОЛОГИЯ");
    push_help_item(&mut lines, "↑ / ↓", "выбрать событие", text_width);
    push_help_item(
        &mut lines,
        "PgUp / PgDn",
        "выбрать на 5 событий выше / ниже",
        text_width,
    );
    push_help_item(
        &mut lines,
        "Enter",
        "открыть статью события",
        text_width,
    );
    push_help_item(&mut lines, "Esc / ←", "назад", text_width);
    push_help_item(&mut lines, "Q", "выход", text_width);

    push_help_section(&mut lines, "ТЕХПРОЦЕСС");
    push_help_item(
        &mut lines,
        "↑ / ↓, PgUp / PgDn, Home / End",
        "прокрутка",
        text_width,
    );
    push_help_item(
        &mut lines,
        "W",
        "открыть статью в браузере (HTML)",
        text_width,
    );
    push_help_item(&mut lines, "Esc / ←", "назад", text_width);
    push_help_item(&mut lines, "Q", "выход", text_width);

    push_help_section(&mut lines, "СПРАВКА");
    push_help_item(
        &mut lines,
        "↑ / ↓, PgUp / PgDn, Home / End",
        "прокрутка",
        text_width,
    );
    push_help_item(
        &mut lines,
        "Esc / Enter / H / F1",
        "закрыть справку",
        text_width,
    );
    push_help_item(&mut lines, "Q", "выход", text_width);

    push_help_section(&mut lines, "КОМАНДЫ CLI");
    push_help_item(&mut lines, "--stats", "статистика базы", text_width);
    push_help_item(
        &mut lines,
        "--search <query>",
        "найти статьи по названию",
        text_width,
    );
    push_help_item(
        &mut lines,
        "--find <query>",
        "полнотекстовый поиск по описаниям",
        text_width,
    );
    push_help_item(&mut lines, "--schematics", "список всех схем", text_width);
    push_help_item(
        &mut lines,
        "--dump <query>",
        "напечатать статью в консоль",
        text_width,
    );
    push_help_item(
        &mut lines,
        "--export <query>",
        "сохранить HTML-страницу",
        text_width,
    );
    push_help_item(
        &mut lines,
        "--embedded",
        "использовать встроенные данные",
        text_width,
    );
    push_help_item(&mut lines, "--version, -V", "версия программы", text_width);
    push_help_item(&mut lines, "--help, -h", "эта справка", text_width);
    push_help_paragraph(
        &mut lines,
        "<query> — числовой ID или название статьи (например: аспирин, тесла).",
        Color::Grey,
        text_width,
    );
    lines.push(RenderLine::plain("", Color::White));

    lines
}

fn build_help_lines(db: &WikiDb, width: usize) -> Vec<RenderLine> {
    build_help_lines_for(
        db.entities.len(),
        db.schematics.len(),
        db.processes.len(),
        width,
    )
}

// ---------------------------------------------------------------------------
// HTML export
// ---------------------------------------------------------------------------

fn html_escape(text: &str) -> String {
    text.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
}

fn export_html(db: &WikiDb, id: u32) -> io::Result<PathBuf> {
    let entity = db
        .entities
        .get(&id)
        .ok_or_else(|| io::Error::new(io::ErrorKind::NotFound, "статья не найдена"))?;

    let year = db
        .timeline
        .get(&id)
        .map(|t| year_label(t.year))
        .unwrap_or_default();

    let mut html = String::with_capacity(32 * 1024);
    writeln!(html, "<!DOCTYPE html>").unwrap();
    writeln!(html, "<html lang=\"ru\">").unwrap();
    writeln!(html, "<head>").unwrap();
    writeln!(html, "<meta charset=\"UTF-8\">").unwrap();
    writeln!(
        html,
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
    )
    .unwrap();
    writeln!(
        html,
        "<title>{} — mini-wiki</title>",
        html_escape(&entity.name)
    )
    .unwrap();
    writeln!(
        html,
        r#"<style>
:root{{--bg:#090d13;--surface:#141a23;--border:#242c38;--text:#e6edf3;--muted:#8b949e;--accent:#388bfd;--accent-soft:rgba(56,139,253,.12)}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:var(--bg);color:var(--text);font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;display:flex;justify-content:center;padding:32px 20px}}
.container{{max-width:900px;width:100%;display:flex;flex-direction:column;gap:22px}}
.badges{{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-bottom:10px}}
.badge{{background:var(--accent-soft);color:var(--accent);font-size:12px;font-weight:600;padding:3px 10px;border-radius:4px;text-transform:uppercase;letter-spacing:.5px}}
.badge-sub{{background:#21262d;color:var(--muted);font-size:11px;padding:2px 8px;border-radius:4px}}
h1{{font-size:clamp(24px,4vw,34px);line-height:1.2;letter-spacing:-.5px}}
.card{{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:20px}}
.card h2{{font-size:13px;font-weight:600;color:var(--accent);text-transform:uppercase;letter-spacing:.6px;margin-bottom:14px}}
.summary{{color:#c9d1d9;font-size:16px}}
table{{width:100%;border-collapse:collapse;font-size:14px}}
td{{padding:8px 0;border-bottom:1px solid #1c232d;color:var(--muted)}}
td.val{{text-align:right;font-weight:600;color:var(--text)}}
pre{{font-family:"Cascadia Code","Fira Code",monospace;font-size:11px;line-height:1.35;background:#040810;color:#39d353;padding:14px;border-radius:6px;overflow-x:auto;border:1px solid var(--border)}}
.caption{{font-size:13px;color:var(--muted);margin-top:10px;font-style:italic}}
.step{{display:flex;gap:14px;padding:12px;background:#0d1117;border-radius:6px;border-left:3px solid var(--accent);margin-bottom:10px}}
.step-num{{font-size:18px;font-weight:700;color:var(--accent);min-width:22px}}
.step-title{{font-weight:600;color:#fff}}
.step-meta{{font-size:12px;color:var(--muted);margin:4px 0}}
.step-rule{{font-size:12px;color:#7ee787}}
.t-item{{display:flex;gap:12px;align-items:baseline;font-size:13px;padding:6px 10px;background:#0d1117;border-left:2px solid var(--border);margin-bottom:6px;border-radius:4px}}
.t-item.current{{background:var(--accent-soft);border-left:3px solid var(--accent);font-weight:600}}
.t-year{{font-family:monospace;font-size:12px;color:var(--accent);min-width:96px}}
.t-cat{{color:var(--muted);font-size:12px}}
.group-title{{font-size:11px;font-weight:600;color:var(--muted);text-transform:uppercase;letter-spacing:.4px;margin:12px 0 7px}}
.chip{{display:inline-block;background:#1c2430;color:#c9d1d9;font-size:12px;padding:4px 10px;margin:0 6px 6px 0;border-radius:4px;border:1px solid #2a3647}}
.chip b{{color:#fff}}
.chip.in{{border-left:2px solid #a371f7}}
footer{{text-align:center;font-size:12px;color:var(--muted);padding:18px 0;border-top:1px solid var(--border)}}
</style>"#
    )
    .unwrap();
    writeln!(html, "</head>").unwrap();
    writeln!(html, "<body><div class=\"container\">").unwrap();

    writeln!(html, "<header><div class=\"badges\">").unwrap();
    writeln!(
        html,
        "<span class=\"badge\">{}</span>",
        html_escape(&entity.category)
    )
    .unwrap();
    if !year.is_empty() {
        writeln!(
            html,
            "<span class=\"badge-sub\">{}</span>",
            html_escape(&year)
        )
        .unwrap();
    }
    writeln!(html, "<span class=\"badge-sub\">#{}</span>", entity.id).unwrap();
    writeln!(html, "</div>").unwrap();
    writeln!(html, "<h1>{}</h1>", html_escape(&entity.name)).unwrap();
    writeln!(html, "</header>").unwrap();

    let summary = if entity.summary.trim().is_empty() {
        "Описание статьи отсутствует в энциклопедии.".to_string()
    } else {
        html_escape(entity.summary.trim()).replace('\n', "<br>")
    };
    writeln!(
        html,
        "<article class=\"card summary\">{}</article>",
        summary
    )
    .unwrap();

    let facts = sorted_facts(db, id);
    if !facts.is_empty() {
        writeln!(
            html,
            "<section class=\"card\"><h2>Параметры и характеристики</h2><table>"
        )
        .unwrap();
        for fact in facts.iter().take(30) {
            let (prop, unit) = fact_label_unit(db, entity, fact);
            let unit_str = if fact
                .str_val
                .as_deref()
                .map(str::trim)
                .unwrap_or("")
                .is_empty()
            {
                unit.map(|u| format!(" {}", u)).unwrap_or_default()
            } else {
                String::new()
            };
            writeln!(
                html,
                "<tr><td>{}</td><td class=\"val\">{} {}</td></tr>",
                html_escape(&prop),
                html_escape(&format_fact_value(fact)),
                html_escape(&unit_str)
            )
            .unwrap();
        }
        writeln!(html, "</table></section>").unwrap();
    }

    if let Some(s) = db.schematics.get(&id) {
        writeln!(
            html,
            "<section class=\"card\"><h2>{} <span class=\"badge-sub\">{}</span></h2>",
            html_escape(&s.title),
            html_escape(&s.kind)
        )
        .unwrap();
        if s.svg.trim().is_empty() {
            writeln!(html, "<pre>{}</pre>", html_escape(&strip_ansi(&s.art))).unwrap();
        } else {
            writeln!(html, "<div style=\"overflow:auto\">{}</div>", s.svg).unwrap();
        }
        if !s.description.trim().is_empty() {
            writeln!(
                html,
                "<div class=\"caption\">{}</div>",
                html_escape(&s.description)
            )
            .unwrap();
        }
        writeln!(html, "</section>").unwrap();
    }

    if let Some(steps) = db.processes.get(&id) {
        if !steps.is_empty() {
            writeln!(
                html,
                "<section class=\"card\"><h2>Пошаговый технологический процесс</h2>"
            )
            .unwrap();
            for step in steps {
                let temp = step
                    .temp
                    .map(|t| format!(" <span style=\"color:#f0883e\">({:.0} °C)</span>", t))
                    .unwrap_or_default();
                writeln!(
                    html,
                    "<div class=\"step\"><div class=\"step-num\">{}</div><div><div class=\"step-title\">{}{}</div><div class=\"step-meta\"><b>Вход:</b> {} &rarr; <b>Выход:</b> {}<br><b>Оборудование:</b> {}</div><div class=\"step-rule\">{}</div></div></div>",
                    step.seq,
                    html_escape(&step.action),
                    temp,
                    html_escape(&step.input),
                    html_escape(&step.output),
                    html_escape(&step.tool),
                    html_escape(&step.instruction)
                )
                .unwrap();
            }
            writeln!(html, "</section>").unwrap();
        }
    }

    if let Some((entries, current_pos)) = make_timeline_entries(db, id) {
        writeln!(
            html,
            "<section class=\"card\"><h2>Хронологический контекст</h2>"
        )
        .unwrap();
        let current_name = html_escape(&entity.name);
        let mut inserted = false;
        for (i, entry) in entries.iter().enumerate() {
            if i == current_pos {
                writeln!(html, "<div class=\"t-item current\"><span class=\"t-year\">{}</span><span>📌 {}</span></div>", html_escape(&year), current_name).unwrap();
                inserted = true;
            }
            let (name, category) = db
                .entities
                .get(&entry.id)
                .map(|e| (e.name.as_str(), e.category.as_str()))
                .unwrap_or(("Неизвестная статья", "Объект"));
            writeln!(
                html,
                "<div class=\"t-item\"><span class=\"t-year\">{}</span><span>{}</span><span class=\"t-cat\">{}</span></div>",
                html_escape(&year_label(entry.year)),
                html_escape(name),
                html_escape(category)
            )
            .unwrap();
        }
        if !inserted {
            writeln!(html, "<div class=\"t-item current\"><span class=\"t-year\">{}</span><span>📌 {}</span></div>", html_escape(&year), current_name).unwrap();
        }
        writeln!(html, "</section>").unwrap();
    }

    let out_links = db.links.get(&id).cloned().unwrap_or_default();
    let in_links = db.incoming.get(&id).cloned().unwrap_or_default();
    if !out_links.is_empty() || !in_links.is_empty() {
        writeln!(
            html,
            "<section class=\"card\"><h2>Связанные объекты графа</h2>"
        )
        .unwrap();

        let mut groups: BTreeMap<String, Vec<(String, u32, String)>> = BTreeMap::new();
        for link in out_links.iter().take(120) {
            let target = match db.entities.get(&link.target_id) {
                Some(e) => e,
                None => continue,
            };
            let (rel, group) = db
                .rel_names
                .get(&link.relation_id)
                .map(|r| (r.fwd.clone(), r.group.clone()))
                .unwrap_or_else(|| ("связан с".to_string(), "Прочее".to_string()));
            let group = if group.trim().is_empty() {
                "Прочее".to_string()
            } else {
                group
            };
            groups.entry(group).or_default().push((
                clean_rel_label(&rel),
                target.id,
                target.name.clone(),
            ));
        }

        for (group, items) in groups {
            writeln!(
                html,
                "<div class=\"group-title\">{}</div>",
                html_escape(&group)
            )
            .unwrap();
            for (rel, _tid, name) in items.into_iter().take(12) {
                writeln!(
                    html,
                    "<span class=\"chip\">{}: <b>{}</b></span>",
                    html_escape(&rel),
                    html_escape(&name)
                )
                .unwrap();
            }
        }

        if !in_links.is_empty() {
            writeln!(
                html,
                "<div class=\"group-title\">Входящие связи (кто ссылается)</div>"
            )
            .unwrap();
            let mut seen: HashSet<u32> = HashSet::new();
            for link in in_links
                .iter()
                .filter(|l| seen.insert(l.target_id))
                .take(15)
            {
                let source = match db.entities.get(&link.target_id) {
                    Some(e) => e,
                    None => continue,
                };
                let rel = db
                    .rel_names
                    .get(&link.relation_id)
                    .map(|r| clean_rel_label(&r.rev))
                    .unwrap_or_else(|| "связан с".to_string());
                writeln!(
                    html,
                    "<span class=\"chip in\">{}: <b>{}</b></span>",
                    html_escape(&rel),
                    html_escape(&source.name)
                )
                .unwrap();
            }
        }
        writeln!(html, "</section>").unwrap();
    }

    writeln!(
        html,
        "<footer>mini-wiki • офлайн база знаний • Native Rust engine</footer>"
    )
    .unwrap();
    writeln!(html, "</div></body></html>").unwrap();

    let path = db.data_dir.join("graph_preview.html");
    std::fs::write(&path, html)?;
    Ok(path)
}

fn open_in_browser(path: &Path) -> io::Result<()> {
    #[cfg(target_os = "windows")]
    {
        Command::new("cmd")
            .args(["/C", "start", ""])
            .arg(path)
            .spawn()?;
    }
    #[cfg(target_os = "macos")]
    {
        Command::new("open").arg(path).spawn()?;
    }
    #[cfg(all(unix, not(target_os = "macos")))]
    {
        Command::new("xdg-open").arg(path).spawn()?;
    }
    Ok(())
}

// ---------------------------------------------------------------------------
// Interactive application
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Mode {
    Article,
    Search,
    Schematic,
    Timeline,
    Process,
    Help,
}

/// Maps Cyrillic layout letters to the Latin key on the same physical key,
/// so shortcuts work with a Russian keyboard layout.
fn normalize_layout_char(ch: char) -> char {
    let lower = ch.to_lowercase().next().unwrap_or(ch);
    match lower {
        'й' => 'q',
        'ц' => 'w',
        'у' => 'e',
        'к' => 'r',
        'е' => 't',
        'н' => 'y',
        'г' => 'u',
        'ш' => 'i',
        'щ' => 'o',
        'з' => 'p',
        'х' => '[',
        'ъ' => ']',
        'ф' => 'a',
        'ы' => 's',
        'в' => 'd',
        'а' => 'f',
        'п' => 'g',
        'р' => 'h',
        'о' => 'j',
        'л' => 'k',
        'д' => 'l',
        'ж' => ';',
        'э' => '\'',
        'я' => 'z',
        'ч' => 'x',
        'с' => 'c',
        'м' => 'v',
        'и' => 'b',
        'т' => 'n',
        'ь' => 'm',
        'б' => ',',
        'ю' => '.',
        'ё' => '`',
        'і' => 's',
        'ї' => ']',
        'є' => '\'',
        _ => ch,
    }
}

fn normalize_command_key(code: KeyCode) -> KeyCode {
    match code {
        KeyCode::Char(ch) => KeyCode::Char(normalize_layout_char(ch)),
        other => other,
    }
}

struct SearchState {
    query: String,
    results: Vec<u32>,
    selected: usize,
}

struct TimelineState {
    entries: Vec<TimelineEntry>,
    current_pos: usize,
    selected: usize,
}

struct App {
    db: WikiDb,
    current_id: u32,
    history: Vec<u32>,
    selected_link: usize,
    scroll: usize,
    jump_buffer: String,
    mode: Mode,
    search: SearchState,
    timeline_state: TimelineState,
    show_dsl: bool,
    toast: Option<String>,
    scroll_to_link: bool,
    quit: bool,
    last_render: Option<(Mode, u16, u16)>,
}

impl App {
    fn new(db: WikiDb) -> Self {
        let start_id = db
            .search("аспирин", 1)
            .first()
            .copied()
            .or_else(|| db.name_index.get("r").copied())
            .unwrap_or_else(|| db.random_id());

        Self {
            db,
            current_id: start_id,
            history: Vec::new(),
            selected_link: 0,
            scroll: 0,
            jump_buffer: String::new(),
            mode: Mode::Article,
            search: SearchState {
                query: String::new(),
                results: Vec::new(),
                selected: 0,
            },
            timeline_state: TimelineState {
                entries: Vec::new(),
                current_pos: 0,
                selected: 0,
            },
            show_dsl: false,
            toast: None,
            scroll_to_link: false,
            quit: false,
            last_render: None,
        }
    }

    fn content_height(term_rows: u16) -> usize {
        term_rows.saturating_sub(3) as usize
    }

    fn navigate_to(&mut self, id: u32) {
        if !self.db.entities.contains_key(&id) {
            self.toast = Some(format!("Статья #{} не найдена", id));
            return;
        }
        if self.current_id != id {
            self.history.push(self.current_id);
            self.current_id = id;
        }
        self.selected_link = 0;
        self.scroll = 0;
        self.jump_buffer.clear();
        self.show_dsl = false;
        self.mode = Mode::Article;
        self.scroll_to_link = false;
    }

    fn go_back(&mut self) {
        self.jump_buffer.clear();
        if self.mode != Mode::Article {
            self.mode = Mode::Article;
            self.scroll = 0;
        } else if let Some(prev) = self.history.pop() {
            self.current_id = prev;
            self.selected_link = 0;
            self.scroll = 0;
        }
    }

    fn enter_search(&mut self) {
        self.mode = Mode::Search;
        self.search.query.clear();
        self.search.results.clear();
        self.search.selected = 0;
        self.scroll = 0;
    }

    fn update_search(&mut self) {
        self.search.results = self.db.search(&self.search.query, 12);
        if self.search.selected >= self.search.results.len() {
            self.search.selected = 0;
        }
    }

    fn prepare_timeline(&mut self) -> bool {
        match make_timeline_entries(&self.db, self.current_id) {
            Some((entries, current_pos)) => {
                let selected = if entries.is_empty() {
                    0
                } else {
                    current_pos.min(entries.len() - 1)
                };
                self.timeline_state = TimelineState {
                    entries,
                    current_pos,
                    selected,
                };
                self.mode = Mode::Timeline;
                self.scroll = 0;
                true
            }
            None => false,
        }
    }

    fn open_schematic(&mut self) {
        if self.db.schematics.contains_key(&self.current_id) {
            self.mode = Mode::Schematic;
            self.show_dsl = false;
            self.scroll = 0;
        } else {
            self.toast = Some("Для этой статьи схема не добавлена".to_string());
        }
    }

    fn open_process(&mut self) {
        if self.db.processes.contains_key(&self.current_id) {
            self.mode = Mode::Process;
            self.scroll = 0;
        } else {
            self.toast = Some("Для этой статьи техпроцесс не описан".to_string());
        }
    }

    fn open_help(&mut self) {
        self.jump_buffer.clear();
        self.mode = Mode::Help;
        self.scroll = 0;
    }

    fn close_help(&mut self) {
        self.mode = Mode::Article;
        self.scroll = 0;
    }

    fn open_web(&mut self) {
        match export_html(&self.db, self.current_id) {
            Ok(path) => {
                let opened = open_in_browser(&path).is_ok();
                self.toast = Some(if opened {
                    format!("Открыто в браузере: {}", path.display())
                } else {
                    format!("Сохранено: {} (браузер не открылся)", path.display())
                });
            }
            Err(err) => {
                self.toast = Some(format!("Не удалось создать HTML: {}", err));
            }
        }
    }

    fn selected_target(&self) -> Option<u32> {
        display_links(&self.db, self.current_id)
            .get(self.selected_link)
            .map(|l| l.target_id)
    }

    fn move_link(&mut self, delta: isize) {
        let links = display_links(&self.db, self.current_id);
        if links.is_empty() {
            return;
        }
        let len = links.len() as isize;
        let mut idx = self.selected_link as isize + delta;
        if idx < 0 {
            idx = len - 1;
        } else if idx >= len {
            idx = 0;
        }
        self.selected_link = idx as usize;
        self.scroll_to_link = true;
    }

    fn handle_key(&mut self, code: KeyCode, modifiers: KeyModifiers) {
        let command_code = normalize_command_key(code);
        if modifiers.contains(KeyModifiers::CONTROL) && command_code == KeyCode::Char('c') {
            self.quit = true;
            return;
        }

        match self.mode {
            Mode::Article => match command_code {
                KeyCode::Char('q') | KeyCode::Char('Q') => self.quit = true,
                KeyCode::Char('r') | KeyCode::Char('R') => {
                    let id = self.db.random_id();
                    self.navigate_to(id);
                }
                KeyCode::Char('/') | KeyCode::Char('?') | KeyCode::Char('.') | KeyCode::Char(',') => {
                    self.enter_search()
                }
                KeyCode::Char('s') | KeyCode::Char('S') => self.open_schematic(),
                KeyCode::Char('t') | KeyCode::Char('T') => {
                    if !self.prepare_timeline() {
                        self.toast = Some("Для этой статьи нет точной датировки".to_string());
                    }
                }
                KeyCode::Char('p') | KeyCode::Char('P') => self.open_process(),
                KeyCode::Char('w') | KeyCode::Char('W') => self.open_web(),
                KeyCode::Char('h') | KeyCode::Char('H') | KeyCode::F(1) => self.open_help(),
                KeyCode::Esc => {
                    if !self.jump_buffer.is_empty() {
                        self.jump_buffer.clear();
                    } else {
                        self.go_back();
                    }
                }
                KeyCode::Backspace => {
                    if !self.jump_buffer.is_empty() {
                        self.jump_buffer.pop();
                        if let Ok(num) = self.jump_buffer.parse::<usize>() {
                            if num >= 1 {
                                let links = display_links(&self.db, self.current_id);
                                if num <= links.len() {
                                    self.selected_link = num - 1;
                                }
                            }
                        }
                    } else {
                        self.go_back();
                    }
                }
                KeyCode::Left => {
                    self.jump_buffer.clear();
                    self.go_back();
                }
                KeyCode::Up => {
                    self.jump_buffer.clear();
                    self.move_link(-1);
                }
                KeyCode::Down => {
                    self.jump_buffer.clear();
                    self.move_link(1);
                }
                KeyCode::PageUp => {
                    self.scroll = self.scroll.saturating_sub(8);
                }
                KeyCode::PageDown => {
                    self.scroll = self.scroll.saturating_add(8);
                }
                KeyCode::Home => self.scroll = 0,
                KeyCode::End => self.scroll = usize::MAX / 2,
                KeyCode::Enter => {
                    if !self.jump_buffer.is_empty() {
                        if let Ok(num) = self.jump_buffer.parse::<usize>() {
                            self.jump_buffer.clear();
                            if num >= 1 {
                                if let Some(link) =
                                    display_links(&self.db, self.current_id).get(num - 1)
                                {
                                    let target = link.target_id;
                                    self.navigate_to(target);
                                }
                            }
                        } else {
                            self.jump_buffer.clear();
                        }
                    } else if let Some(target) = self.selected_target() {
                        self.navigate_to(target);
                    }
                }
                KeyCode::Char(c) if c.is_ascii_digit() => {
                    self.jump_buffer.push(c);
                    if let Ok(num) = self.jump_buffer.parse::<usize>() {
                        let links = display_links(&self.db, self.current_id);
                        if num >= 1 && num <= links.len() {
                            self.selected_link = num - 1;
                            self.scroll_to_link = true;
                        }
                    }
                }
                _ => {}
            },
            Mode::Search => match code {
                KeyCode::Esc => {
                    self.mode = Mode::Article;
                    self.scroll = 0;
                }
                KeyCode::Enter => {
                    if let Some(&id) = self.search.results.get(self.search.selected) {
                        self.navigate_to(id);
                    }
                }
                KeyCode::Up => {
                    if self.search.selected > 0 {
                        self.search.selected -= 1;
                    } else if !self.search.results.is_empty() {
                        self.search.selected = self.search.results.len() - 1;
                    }
                }
                KeyCode::Down => {
                    if !self.search.results.is_empty() {
                        self.search.selected =
                            (self.search.selected + 1) % self.search.results.len();
                    }
                }
                KeyCode::PageUp => {
                    self.search.selected = self.search.selected.saturating_sub(5);
                }
                KeyCode::PageDown => {
                    if !self.search.results.is_empty() {
                        self.search.selected =
                            (self.search.selected + 5).min(self.search.results.len() - 1);
                    }
                }
                KeyCode::Backspace => {
                    self.search.query.pop();
                    self.update_search();
                }
                KeyCode::Char(c)
                    if modifiers.contains(KeyModifiers::CONTROL)
                        && normalize_layout_char(c) == 'u' =>
                {
                    self.search.query.clear();
                    self.update_search();
                }
                KeyCode::Char(c) => {
                    if !modifiers.contains(KeyModifiers::CONTROL) {
                        self.search.query.push(c);
                        self.update_search();
                    }
                }
                _ => {}
            },
            Mode::Schematic => match command_code {
                KeyCode::Esc | KeyCode::Left => {
                    self.mode = Mode::Article;
                    self.scroll = 0;
                }
                KeyCode::Char('q') | KeyCode::Char('Q') => self.quit = true,
                KeyCode::Char('d') | KeyCode::Char('D') => {
                    self.show_dsl = !self.show_dsl;
                    self.scroll = 0;
                }
                KeyCode::Char('w') | KeyCode::Char('W') => self.open_web(),
                KeyCode::Up => self.scroll = self.scroll.saturating_sub(1),
                KeyCode::Down => self.scroll = self.scroll.saturating_add(1),
                KeyCode::PageUp => self.scroll = self.scroll.saturating_sub(10),
                KeyCode::PageDown => self.scroll = self.scroll.saturating_add(10),
                KeyCode::Home => self.scroll = 0,
                KeyCode::End => self.scroll = usize::MAX / 2,
                _ => {}
            },
            Mode::Process => match command_code {
                KeyCode::Esc | KeyCode::Left => {
                    self.mode = Mode::Article;
                    self.scroll = 0;
                }
                KeyCode::Char('q') | KeyCode::Char('Q') => self.quit = true,
                KeyCode::Char('w') | KeyCode::Char('W') => self.open_web(),
                KeyCode::Up => self.scroll = self.scroll.saturating_sub(1),
                KeyCode::Down => self.scroll = self.scroll.saturating_add(1),
                KeyCode::PageUp => self.scroll = self.scroll.saturating_sub(10),
                KeyCode::PageDown => self.scroll = self.scroll.saturating_add(10),
                KeyCode::Home => self.scroll = 0,
                KeyCode::End => self.scroll = usize::MAX / 2,
                _ => {}
            },
            Mode::Timeline => match command_code {
                KeyCode::Esc | KeyCode::Left => {
                    self.mode = Mode::Article;
                    self.scroll = 0;
                }
                KeyCode::Char('q') | KeyCode::Char('Q') => self.quit = true,
                KeyCode::Up => {
                    if self.timeline_state.selected > 0 {
                        self.timeline_state.selected -= 1;
                    }
                }
                KeyCode::Down => {
                    if !self.timeline_state.entries.is_empty() {
                        self.timeline_state.selected =
                            (self.timeline_state.selected + 1) % self.timeline_state.entries.len();
                    }
                }
                KeyCode::PageUp => {
                    self.timeline_state.selected = self.timeline_state.selected.saturating_sub(5);
                }
                KeyCode::PageDown => {
                    if !self.timeline_state.entries.is_empty() {
                        self.timeline_state.selected = (self.timeline_state.selected + 5)
                            .min(self.timeline_state.entries.len() - 1);
                    }
                }
                KeyCode::Enter => {
                    if let Some(entry) = self
                        .timeline_state
                        .entries
                        .get(self.timeline_state.selected)
                    {
                        let id = entry.id;
                        self.navigate_to(id);
                    }
                }
                _ => {}
            },
            Mode::Help => match command_code {
                KeyCode::Esc
                | KeyCode::Enter
                | KeyCode::F(1)
                | KeyCode::Char('h')
                | KeyCode::Char('H') => self.close_help(),
                KeyCode::Char('q') | KeyCode::Char('Q') => self.quit = true,
                KeyCode::Up => self.scroll = self.scroll.saturating_sub(1),
                KeyCode::Down => self.scroll = self.scroll.saturating_add(1),
                KeyCode::PageUp => self.scroll = self.scroll.saturating_sub(10),
                KeyCode::PageDown => self.scroll = self.scroll.saturating_add(10),
                KeyCode::Home => self.scroll = 0,
                KeyCode::End => self.scroll = usize::MAX / 2,
                _ => {}
            },
        }
    }

    fn run(&mut self) -> io::Result<()> {
        let mut out = stdout();
        enable_raw_mode()?;
        execute!(out, EnterAlternateScreen, Hide)?;

        let result = self.event_loop(&mut out);

        execute!(out, LeaveAlternateScreen, Show)?;
        disable_raw_mode()?;
        result
    }

    fn event_loop(&mut self, out: &mut io::Stdout) -> io::Result<()> {
        self.render(out)?;
        while !self.quit {
            if event::poll(Duration::from_millis(500))? {
                match event::read()? {
                    Event::Key(key) if key.kind == KeyEventKind::Press => {
                        self.toast = None;
                        self.handle_key(key.code, key.modifiers);
                    }
                    Event::Resize(_, _) => {}
                    _ => {}
                }
                if !self.quit {
                    self.render(out)?;
                }
            }
        }
        Ok(())
    }

    fn render(&mut self, out: &mut io::Stdout) -> io::Result<()> {
        let (cols, term_rows) = size().unwrap_or((80, 24));
        let width = (cols as usize).min(MAX_WIDTH).saturating_sub(1).max(40);

        let state = (self.mode, cols, term_rows);
        if self.last_render != Some(state) {
            reset_frame_cache(term_rows as usize);
            queue!(out, MoveTo(0, 0), Clear(ClearType::All))?;
            self.last_render = Some(state);
        }

        match self.mode {
            Mode::Article => self.render_article(out, width, term_rows)?,
            Mode::Search => self.render_search(out, width, term_rows)?,
            Mode::Schematic => self.render_schematic(out, width, term_rows)?,
            Mode::Process => self.render_process(out, width, term_rows)?,
            Mode::Timeline => self.render_timeline(out, width, term_rows)?,
            Mode::Help => self.render_help(out, width, term_rows)?,
        }

        out.flush()
    }

    fn draw_bar(
        &self,
        out: &mut io::Stdout,
        width: usize,
        items: &[(&str, Color)],
    ) -> io::Result<()> {
        let mut spans: Vec<Span> = items
            .iter()
            .map(|(text, bg)| Span {
                text: format!(" {} ", text),
                fg: Color::White,
                bg: Some(*bg),
            })
            .collect();
        spans.push(Span {
            text: String::new(),
            fg: Color::DarkGrey,
            bg: Some(Color::DarkGrey),
        });
        draw_line(out, 0, width, &RenderLine { spans })
    }

    fn draw_status(
        &self,
        out: &mut io::Stdout,
        width: usize,
        row: u16,
        text: String,
        color: Color,
    ) -> io::Result<()> {
        draw_line(out, row, width, &RenderLine::plain(text, color))
    }

    fn draw_scroll_status(
        &self,
        out: &mut io::Stdout,
        width: usize,
        row: u16,
        total: usize,
        height: usize,
        scroll: usize,
    ) -> io::Result<()> {
        let start = if total == 0 {
            0
        } else {
            scroll.min(total - 1) + 1
        };
        let end = (scroll + height).min(total);
        draw_line(
            out,
            row,
            width,
            &RenderLine::plain(
                format!("  строки {}-{} из {}", start, end, total),
                Color::DarkGrey,
            ),
        )
    }

    fn footer_rows(term_rows: u16) -> (u16, u16) {
        (term_rows.saturating_sub(2), term_rows.saturating_sub(1))
    }

    fn render_article(
        &mut self,
        out: &mut io::Stdout,
        width: usize,
        term_rows: u16,
    ) -> io::Result<()> {
        self.draw_bar(
            out,
            width,
            &[
                ("Esc Назад", Color::DarkBlue),
                ("R Рандом", Color::DarkCyan),
                ("/ Поиск", Color::DarkGreen),
                ("W Веб", Color::DarkMagenta),
                ("Q Выход", Color::DarkRed),
            ],
        )?;

        let view = build_article_lines(&self.db, self.current_id, self.selected_link, width);
        let height = Self::content_height(term_rows).max(1);

        if self.scroll_to_link {
            if let Some(&row) = view.link_rows.get(self.selected_link) {
                if row < self.scroll {
                    self.scroll = row;
                } else if row >= self.scroll + height {
                    self.scroll = row + 1 - height;
                }
            }
            self.scroll_to_link = false;
        }

        let max_scroll = view.lines.len().saturating_sub(height);
        self.scroll = self.scroll.min(max_scroll);

        draw_viewport(out, &view.lines, 1, height, width, self.scroll)?;

        let (status_row, hint_row) = Self::footer_rows(term_rows);
        if !self.jump_buffer.is_empty() {
            let links = display_links(&self.db, self.current_id);
            let text = if let Ok(num) = self.jump_buffer.parse::<usize>() {
                if num >= 1 && num <= links.len() {
                    let name = links
                        .get(num - 1)
                        .and_then(|l| self.db.entities.get(&l.target_id))
                        .map(|e| e.name.clone())
                        .unwrap_or_else(|| format!("Статья #{}", num));
                    format!(
                        "  номер {}: {}  —  Enter открыть · Backspace/ESC стереть",
                        self.jump_buffer, name
                    )
                } else {
                    format!(
                        "  номер {}: нет такой ссылки  —  Backspace/ESC стереть",
                        self.jump_buffer
                    )
                }
            } else {
                String::new()
            };
            draw_line(
                out,
                status_row,
                width,
                &RenderLine::highlighted(text, Color::Black, Color::Yellow),
            )?;
        } else if let Some(toast) = &self.toast {
            self.draw_status(out, width, status_row, format!("  {}", toast), Color::Green)?;
        } else {
            self.draw_scroll_status(
                out,
                width,
                status_row,
                view.lines.len(),
                height,
                self.scroll,
            )?;
        }

        let mut hints = String::from(
            "  ↑↓ ссылки · Enter открыть · Esc назад · / поиск · H справка · Q выход",
        );
        if self.db.schematics.contains_key(&self.current_id) {
            hints.push_str(" · S схема");
        }
        if self.db.timeline.contains_key(&self.current_id) {
            hints.push_str(" · T хроно");
        }
        if self.db.processes.contains_key(&self.current_id) {
            hints.push_str(" · P шаги");
        }
        self.draw_status(out, width, hint_row, hints, Color::DarkCyan)?;

        Ok(())
    }

    fn render_search(
        &mut self,
        out: &mut io::Stdout,
        width: usize,
        term_rows: u16,
    ) -> io::Result<()> {
        let banner = format!(
            "  ПОИСК ПО БАЗЕ ЗНАНИЙ — {} статей",
            fmt_num(self.db.entities.len())
        );
        draw_line(
            out,
            0,
            width,
            &RenderLine::highlighted(banner, Color::Black, Color::Cyan),
        )?;

        let query_line = if self.search.query.is_empty() {
            RenderLine::colored(vec![
                ("  Запрос: ".to_string(), Color::Yellow),
                (
                    "введите название (например: аспирин, тесла, r)".to_string(),
                    Color::DarkGrey,
                ),
            ])
        } else {
            RenderLine::colored(vec![
                ("  Запрос: ".to_string(), Color::Yellow),
                (self.search.query.clone(), Color::White),
                ("█".to_string(), Color::Cyan),
            ])
        };
        draw_line(out, 1, width, &query_line)?;
        draw_line(
            out,
            2,
            width,
            &RenderLine::plain(
                format!("  {}", "─".repeat(width.saturating_sub(2))),
                Color::DarkGrey,
            ),
        )?;

        let list_top = 3u16;
        let footer_row = term_rows.saturating_sub(1);
        let height = footer_row.saturating_sub(list_top).saturating_sub(1) as usize;
        let offset = if height > 0 && self.search.selected >= height {
            self.search.selected + 1 - height
        } else {
            0
        };

        if self.search.query.trim().is_empty() {
            draw_line(
                out,
                list_top,
                width,
                &RenderLine::plain(
                    "  Начните вводить текст. Поиск мгновенно находит статьи по префиксу и совпадению.",
                    Color::Grey,
                ),
            )?;
            draw_line(
                out,
                list_top + 1,
                width,
                &RenderLine::plain(
                    "  Стрелки ВВЕРХ/ВНИЗ — выбор, ENTER — открыть, ESC — вернуться.",
                    Color::Grey,
                ),
            )?;
        } else if self.search.results.is_empty() {
            draw_line(
                out,
                list_top,
                width,
                &RenderLine::plain(
                    format!("  Ничего не найдено по запросу \"{}\"", self.search.query),
                    Color::Red,
                ),
            )?;
        } else {
            for (i, &id) in self
                .search
                .results
                .iter()
                .enumerate()
                .skip(offset)
                .take(height)
            {
                if let Some(entity) = self.db.entities.get(&id) {
                    let row = list_top + (i - offset) as u16;
                    let cat = if is_generic_category(&entity.category) {
                        String::new()
                    } else {
                        format!("  —  {}", entity.category)
                    };
                    let line = if i == self.search.selected {
                        RenderLine::highlighted(
                            format!("  ▶ [{:2}] {}{} ", i + 1, entity.name, cat),
                            Color::Black,
                            Color::Yellow,
                        )
                    } else {
                        RenderLine::colored(vec![
                            (format!("    [{:2}] ", i + 1), Color::Yellow),
                            (entity.name.clone(), Color::White),
                            (cat, Color::DarkGrey),
                        ])
                    };
                    draw_line(out, row, width, &line)?;
                }
            }
        }

        let status = if self.search.results.is_empty() {
            "  найдено: 0".to_string()
        } else {
            format!(
                "  выбрано {}/{}",
                self.search.selected + 1,
                self.search.results.len()
            )
        };
        draw_line(
            out,
            footer_row.saturating_sub(1),
            width,
            &RenderLine::plain(status, Color::DarkGrey),
        )?;
        draw_line(
            out,
            footer_row,
            width,
            &RenderLine::plain(
                "  ↑↓ выбор · Enter открыть · Esc отмена · Ctrl+U очистить",
                Color::DarkCyan,
            ),
        )?;
        Ok(())
    }

    fn render_schematic(
        &mut self,
        out: &mut io::Stdout,
        width: usize,
        term_rows: u16,
    ) -> io::Result<()> {
        self.draw_bar(
            out,
            width,
            &[
                ("Esc Назад", Color::DarkBlue),
                ("D DSL", Color::DarkCyan),
                ("W Веб", Color::DarkMagenta),
                ("Q Выход", Color::DarkRed),
            ],
        )?;
        let lines = build_schematic_lines(&self.db, self.current_id, self.show_dsl, width);
        let height = Self::content_height(term_rows).max(1);
        let max_scroll = lines.len().saturating_sub(height);
        self.scroll = self.scroll.min(max_scroll);
        draw_viewport(out, &lines, 1, height, width, self.scroll)?;

        let (status_row, hint_row) = Self::footer_rows(term_rows);
        self.draw_scroll_status(out, width, status_row, lines.len(), height, self.scroll)?;
        self.draw_status(
            out,
            width,
            hint_row,
            "  ↑↓ / PgUp / PgDn прокрутка · D векторный DSL · W веб · Esc назад · Q выход"
                .to_string(),
            Color::DarkCyan,
        )?;
        Ok(())
    }

    fn render_process(
        &mut self,
        out: &mut io::Stdout,
        width: usize,
        term_rows: u16,
    ) -> io::Result<()> {
        self.draw_bar(
            out,
            width,
            &[
                ("Esc Назад", Color::DarkBlue),
                ("W Веб", Color::DarkMagenta),
                ("Q Выход", Color::DarkRed),
            ],
        )?;
        let lines = build_process_lines(&self.db, self.current_id, width);
        let height = Self::content_height(term_rows).max(1);
        let max_scroll = lines.len().saturating_sub(height);
        self.scroll = self.scroll.min(max_scroll);
        draw_viewport(out, &lines, 1, height, width, self.scroll)?;

        let (status_row, hint_row) = Self::footer_rows(term_rows);
        self.draw_scroll_status(out, width, status_row, lines.len(), height, self.scroll)?;
        self.draw_status(
            out,
            width,
            hint_row,
            "  ↑↓ / PgUp / PgDn прокрутка · Esc назад · Q выход".to_string(),
            Color::DarkCyan,
        )?;
        Ok(())
    }

    fn render_timeline(
        &mut self,
        out: &mut io::Stdout,
        width: usize,
        term_rows: u16,
    ) -> io::Result<()> {
        self.draw_bar(
            out,
            width,
            &[
                ("Esc Назад", Color::DarkBlue),
                ("Enter Открыть", Color::DarkGreen),
                ("Q Выход", Color::DarkRed),
            ],
        )?;
        let lines = build_timeline_lines(
            &self.db,
            self.current_id,
            &self.timeline_state.entries,
            self.timeline_state.current_pos,
            self.timeline_state.selected,
            width,
        );
        let height = Self::content_height(term_rows).max(1);
        draw_viewport(out, &lines, 1, height, width, 0)?;

        let (status_row, hint_row) = Self::footer_rows(term_rows);
        let selected_name = self
            .timeline_state
            .entries
            .get(self.timeline_state.selected)
            .and_then(|entry| self.db.entities.get(&entry.id))
            .map(|e| e.name.clone())
            .unwrap_or_else(|| "—".to_string());
        self.draw_status(
            out,
            width,
            status_row,
            format!("  выбрано: {}", selected_name),
            Color::Yellow,
        )?;
        self.draw_status(
            out,
            width,
            hint_row,
            "  ↑↓ выбор · Enter открыть статью · Esc назад · Q выход".to_string(),
            Color::DarkCyan,
        )?;
        Ok(())
    }

    fn render_help(
        &mut self,
        out: &mut io::Stdout,
        width: usize,
        term_rows: u16,
    ) -> io::Result<()> {
        self.draw_bar(
            out,
            width,
            &[
                ("Esc / H / F1 Закрыть", Color::DarkBlue),
                ("Q Выход", Color::DarkRed),
            ],
        )?;
        let lines = build_help_lines(&self.db, width);
        let height = Self::content_height(term_rows).max(1);
        let max_scroll = lines.len().saturating_sub(height);
        self.scroll = self.scroll.min(max_scroll);
        draw_viewport(out, &lines, 1, height, width, self.scroll)?;

        let (status_row, hint_row) = Self::footer_rows(term_rows);
        self.draw_scroll_status(out, width, status_row, lines.len(), height, self.scroll)?;
        self.draw_status(
            out,
            width,
            hint_row,
            "  ↑↓ / PgUp / PgDn прокрутка · Esc / Enter / H / F1 закрыть · Q выход".to_string(),
            Color::DarkCyan,
        )?;
        Ok(())
    }
}

// ---------------------------------------------------------------------------
// Headless helpers (--dump / --export)
// ---------------------------------------------------------------------------

fn render_line_text(line: &RenderLine) -> String {
    let mut out = String::new();
    for span in &line.spans {
        out.push_str(&span.text);
    }
    out.trim_end().to_string()
}

fn write_out(text: &str) {
    let stdout = io::stdout();
    let mut lock = stdout.lock();
    let _ = lock.write_all(text.as_bytes());
}

fn print_lines(lines: &[RenderLine]) {
    let mut out = String::new();
    for line in lines {
        out.push_str(&render_line_text(line));
        out.push('\n');
    }
    write_out(&out);
}

fn resolve_entity(db: &WikiDb, query: &str) -> Option<u32> {
    let query = query.trim();
    if query.is_empty() {
        return None;
    }
    if let Ok(id) = query.parse::<u32>() {
        if db.entities.contains_key(&id) {
            return Some(id);
        }
    }
    db.search(query, 1).first().copied()
}

fn version_line() -> String {
    format!("mini-wiki {}", env!("CARGO_PKG_VERSION"))
}

fn usage_text() -> &'static str {
    "mini-wiki — офлайн-энциклопедия (Native Rust engine)\n\
     \n\
     Использование:\n\
     \x20 mini-wiki.exe [data]                  интерактивный просмотр\n\
     \x20 mini-wiki.exe [data] --dump <query>   напечатать статью в консоль\n\
     \x20 mini-wiki.exe [data] --export <query> сохранить HTML-страницу\n\
     \x20 mini-wiki.exe [data] --search <query> найти статьи по названию\n\
     \x20 mini-wiki.exe [data] --find <query>   полнотекстовый поиск по описаниям\n\
     \x20 mini-wiki.exe [data] --schematics     список всех схем\n\
     \x20 mini-wiki.exe [data] --embedded       использовать встроенные данные\n\
     \x20 mini-wiki.exe [data] --stats          статистика базы\n\
     \x20 mini-wiki.exe [data] --version        показать версию и выйти (также -V)\n\
     \x20 mini-wiki.exe [data] --help           эта справка (также -h)\n\
     \n\
     <query> — числовой ID или название статьи (например: аспирин, тесла).\n"
}

fn print_usage() {
    write_out(usage_text());
}

fn print_stats(db: &WikiDb) {
    let mut out = String::new();
    writeln!(out, "mini-wiki — статистика базы").unwrap();
    writeln!(out, "  статей:        {}", fmt_num(db.entities.len())).unwrap();
    writeln!(out, "  подробных 120+: {}", fmt_num(db.rich_ids.len())).unwrap();
    writeln!(
        out,
        "  связей:        {}",
        fmt_num(db.links.values().map(Vec::len).sum::<usize>())
    )
    .unwrap();
    writeln!(
        out,
        "  фактов:        {}",
        fmt_num(db.facts.values().map(Vec::len).sum::<usize>())
    )
    .unwrap();
    writeln!(out, "  датировок:     {}", fmt_num(db.timeline.len())).unwrap();
    writeln!(out, "  схем:          {}", fmt_num(db.schematics.len())).unwrap();
    let dsl_count = db
        .schematics
        .values()
        .filter(|s| !s.dsl.trim().is_empty())
        .count();
    writeln!(out, "  с vector DSL:  {}", fmt_num(dsl_count)).unwrap();
    writeln!(out, "  техпроцессов:  {}", fmt_num(db.processes.len())).unwrap();
    if db.embedded {
        writeln!(out, "  данные:        встроенные").unwrap();
    } else {
        writeln!(out, "  данные:        {}", db.data_dir.display()).unwrap();
    }
    write_out(&out);
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let mut data_arg = "data".to_string();
    let mut dump: Option<String> = None;
    let mut export: Option<String> = None;
    let mut search: Option<String> = None;
    let mut find: Option<String> = None;
    let mut list_schematics = false;
    let mut force_embedded = false;
    let mut stats = false;
    let mut help = false;
    let mut version = false;

    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--dump" => {
                i += 1;
                match args.get(i) {
                    Some(value) => dump = Some(value.clone()),
                    None => {
                        eprintln!("Опция --dump требует запрос: --dump <id|название>");
                        std::process::exit(2);
                    }
                }
            }
            "--export" => {
                i += 1;
                match args.get(i) {
                    Some(value) => export = Some(value.clone()),
                    None => {
                        eprintln!("Опция --export требует запрос: --export <id|название>");
                        std::process::exit(2);
                    }
                }
            }
            "--stats" => stats = true,
            "--schematics" => list_schematics = true,
            "--embedded" => force_embedded = true,
            "--search" => {
                i += 1;
                match args.get(i) {
                    Some(value) => search = Some(value.clone()),
                    None => {
                        eprintln!("Опция --search требует запрос: --search <название>");
                        std::process::exit(2);
                    }
                }
            }
            "--find" => {
                i += 1;
                match args.get(i) {
                    Some(value) => find = Some(value.clone()),
                    None => {
                        eprintln!("Опция --find требует запрос: --find <текст>");
                        std::process::exit(2);
                    }
                }
            }
            "--help" | "-h" => help = true,
            "--version" | "-V" => version = true,
            value if !value.starts_with('-') => data_arg = value.to_string(),
            _ => {}
        }
        i += 1;
    }

    if help {
        print_usage();
        return;
    }

    if version {
        write_out(&format!("{}\n", version_line()));
        return;
    }

    let mut path = PathBuf::from(&data_arg);
    if !force_embedded && !path.exists() {
        for candidate in ["../data", "../../data", "../../../data"] {
            let alt = PathBuf::from(candidate);
            if alt.exists() {
                path = alt;
                break;
            }
        }
    }

    let db_result = if force_embedded {
        #[cfg(feature = "embedded")]
        {
            WikiDb::load_embedded()
        }
        #[cfg(not(feature = "embedded"))]
        {
            eprintln!("Эта сборка не содержит встроенных данных.");
            eprintln!("Соберите её с флагом --features embedded.");
            std::process::exit(1);
        }
    } else if path.exists() {
        WikiDb::load_from_dir(&path)
    } else {
        #[cfg(feature = "embedded")]
        {
            WikiDb::load_embedded()
        }
        #[cfg(not(feature = "embedded"))]
        {
            eprintln!("Каталог с данными не найден: {}", path.display());
            eprintln!("Запустите из каталога проекта или укажите путь: mini-wiki.exe <data>");
            std::process::exit(1);
        }
    };

    let db = match db_result {
        Ok(db) => db,
        Err(err) => {
            eprintln!("Не удалось загрузить базу: {}", err);
            std::process::exit(1);
        }
    };

    if stats {
        print_stats(&db);
        return;
    }

    if list_schematics {
        let mut items: Vec<(&u32, &Schematic)> = db.schematics.iter().collect();
        items.sort_by(|a, b| {
            a.1.kind
                .cmp(&b.1.kind)
                .then_with(|| a.1.title.cmp(&b.1.title))
        });
        let mut out = String::new();
        writeln!(out, "Схем: {}\n", items.len()).unwrap();
        let mut last_kind = String::new();
        for (id, schematic) in items {
            if schematic.kind != last_kind {
                last_kind = schematic.kind.clone();
                writeln!(out, "\n{}", last_kind).unwrap();
            }
            writeln!(
                out,
                "  #{:<7} {}{}",
                id,
                truncate_to_width(&schematic.title, 72),
                if schematic.dsl.trim().is_empty() {
                    ""
                } else {
                    " · DSL"
                }
            )
            .unwrap();
        }
        write_out(&out);
        return;
    }

    if let Some(query) = search {
        let ids = db.search(&query, 20);
        if ids.is_empty() {
            eprintln!("Ничего не найдено: {}", query);
            std::process::exit(1);
        }
        let mut out = String::new();
        writeln!(out, "Найдено: {}\n", ids.len()).unwrap();
        for id in ids {
            if let Some(entity) = db.entities.get(&id) {
                writeln!(
                    out,
                    "  #{:<7} {}{}",
                    entity.id,
                    truncate_to_width(&entity.name, 70),
                    if entity.category.is_empty() {
                        String::new()
                    } else {
                        format!("  ({})", truncate_to_width(&entity.category, 34))
                    }
                )
                .unwrap();
            }
        }
        write_out(&out);
        return;
    }

    if let Some(query) = find {
        let terms: Vec<String> = query
            .to_lowercase()
            .split_whitespace()
            .map(|term| term.to_string())
            .collect();
        if terms.is_empty() {
            eprintln!("Пустой запрос для --find");
            std::process::exit(2);
        }
        let term_refs: Vec<&str> = terms.iter().map(String::as_str).collect();
        let mut hits: Vec<&Entity> = db
            .entities
            .values()
            .filter(|entity| {
                let name = entity.name.to_lowercase();
                let summary = entity.summary.to_lowercase();
                term_refs
                    .iter()
                    .all(|term| name.contains(term) || summary.contains(term))
            })
            .collect();
        hits.sort_by_key(|entity| entity.id);
        if hits.is_empty() {
            eprintln!("Ничего не найдено: {}", query);
            std::process::exit(1);
        }
        let total = hits.len();
        let mut out = String::new();
        writeln!(
            out,
            "Найдено статей: {} (показаны первые {})\n",
            fmt_num(total),
            hits.len().min(20)
        )
        .unwrap();
        for entity in hits.iter().take(20) {
            writeln!(
                out,
                "  #{:<7} {}{}",
                entity.id,
                truncate_to_width(&entity.name, 70),
                if entity.category.is_empty() {
                    String::new()
                } else {
                    format!("  ({})", truncate_to_width(&entity.category, 34))
                }
            )
            .unwrap();
            if !entity.summary.is_empty() {
                writeln!(out, "           {}", search_snippet(&entity.summary, &term_refs, 96))
                    .unwrap();
            }
        }
        write_out(&out);
        return;
    }

    if let Some(query) = dump {
        let id = match resolve_entity(&db, &query) {
            Some(id) => id,
            None => {
                eprintln!("Статья не найдена: {}", query);
                std::process::exit(1);
            }
        };
        let view = build_article_lines(&db, id, 0, 100);
        print_lines(&view.lines);
        if db.schematics.contains_key(&id) {
            write_out("\n=== СХЕМА ===\n\n");
            print_lines(&build_schematic_lines(&db, id, false, 100));
        }
        if db.processes.contains_key(&id) {
            write_out("\n=== ТЕХПРОЦЕСС ===\n\n");
            print_lines(&build_process_lines(&db, id, 100));
        }
        if let Some((entries, current_pos)) = make_timeline_entries(&db, id) {
            write_out("\n=== ХРОНОЛОГИЯ ===\n\n");
            print_lines(&build_timeline_lines(
                &db,
                id,
                &entries,
                current_pos,
                0,
                100,
            ));
        }
        return;
    }

    if let Some(query) = export {
        let id = match resolve_entity(&db, &query) {
            Some(id) => id,
            None => {
                eprintln!("Статья не найдена: {}", query);
                std::process::exit(1);
            }
        };
        match export_html(&db, id) {
            Ok(path) => write_out(&format!("Сохранено: {}\n", path.display())),
            Err(err) => {
                eprintln!("Ошибка экспорта: {}", err);
                std::process::exit(1);
            }
        }
        return;
    }

    if !io::stdin().is_terminal() {
        eprintln!("Интерактивный режим требует терминал.");
        eprintln!("Используйте --dump <query>, --export <query> или --stats.");
        return;
    }

    let mut app = App::new(db);
    if let Err(err) = app.run() {
        eprintln!("Ошибка терминала: {}", err);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn formats_thousands_with_spaces() {
        assert_eq!(fmt_num(452_222), "452 222");
        assert_eq!(fmt_num(1_000_000), "1 000 000");
        assert_eq!(fmt_int(-1_234), "-1 234");
    }

    #[test]
    fn formats_years() {
        assert_eq!(year_label(1897), "1897 г.");
        assert_eq!(year_label(-216), "216 г. до н.э.");
        assert_eq!(year_label(0), "0 г.");
    }

    #[test]
    fn truncates_by_display_width() {
        assert_eq!(truncate_to_width("Привет", 4), "Прив");
        assert_eq!(truncate_to_width("abc", 10), "abc");
        assert_eq!(truncate_to_width("abc", 0), "");
    }

    #[test]
    fn cleans_relation_labels() {
        assert_eq!(
            clean_rel_label("🔹 Является (тип/класс)"),
            "Является (тип/класс)"
        );
        assert_eq!(clean_rel_label("🔺 Подкласс"), "Подкласс");
        assert_eq!(clean_rel_label("🔹"), "связан с");
    }

    #[test]
    fn parses_ansi_colors() {
        let line = ansi_line("\u{1b}[36mЦиан\u{1b}[0m обычный", Color::Green);
        assert_eq!(line.spans.len(), 2);
        assert_eq!(line.spans[0].text, "Циан");
        assert_eq!(line.spans[0].fg, Color::DarkCyan);
        assert_eq!(line.spans[1].text, " обычный");
        assert_eq!(line.spans[1].fg, Color::Green);
    }

    #[test]
    fn strips_ansi_completely() {
        assert_eq!(strip_ansi("\u{1b}[36mПривет\u{1b}[0m, мир"), "Привет, мир");
    }

    #[test]
    fn skips_unchanged_lines_between_frames() {
        reset_frame_cache(4);
        let line = RenderLine::plain("строка", Color::White);
        let mut first: Vec<u8> = Vec::new();
        draw_line(&mut first, 0, 20, &line).unwrap();
        assert!(!first.is_empty());

        let mut second: Vec<u8> = Vec::new();
        draw_line(&mut second, 0, 20, &line).unwrap();
        assert!(second.is_empty(), "unchanged line must not be redrawn");

        let changed = RenderLine::plain("другая строка", Color::White);
        let mut third: Vec<u8> = Vec::new();
        draw_line(&mut third, 0, 20, &changed).unwrap();
        assert!(!third.is_empty(), "changed line must be redrawn");
    }

    #[test]
    fn maps_russian_layout_shortcuts() {
        assert_eq!(normalize_layout_char('й'), 'q');
        assert_eq!(normalize_layout_char('Й'), 'q');
        assert_eq!(normalize_layout_char('ы'), 's');
        assert_eq!(normalize_layout_char('е'), 't');
        assert_eq!(normalize_layout_char('з'), 'p');
        assert_eq!(normalize_layout_char('ц'), 'w');
        assert_eq!(normalize_layout_char('к'), 'r');
        assert_eq!(normalize_layout_char('в'), 'd');
        assert_eq!(normalize_layout_char('с'), 'c');
        assert_eq!(normalize_layout_char('г'), 'u');
        assert_eq!(normalize_layout_char('x'), 'x');
        assert_eq!(
            normalize_command_key(KeyCode::Char('ы')),
            KeyCode::Char('s')
        );
        assert_eq!(
            normalize_command_key(KeyCode::Char('Q')),
            KeyCode::Char('Q')
        );
    }

    #[test]
    fn maps_russian_help_key_to_h() {
        assert_eq!(normalize_layout_char('р'), 'h');
        assert_eq!(normalize_layout_char('Р'), 'h');
        assert_eq!(
            normalize_command_key(KeyCode::Char('р')),
            KeyCode::Char('h')
        );
        assert_eq!(
            normalize_command_key(KeyCode::Char('Р')),
            KeyCode::Char('h')
        );
    }

    #[test]
    fn formats_version_line() {
        assert_eq!(
            version_line(),
            format!("mini-wiki {}", env!("CARGO_PKG_VERSION"))
        );
    }

    #[test]
    fn usage_mentions_version_flag() {
        let usage = usage_text();
        assert!(usage.contains("--version"));
        assert!(usage.contains("-V"));
        assert!(usage.contains("--help"));
    }

    fn help_plain_text(lines: &[RenderLine]) -> String {
        lines
            .iter()
            .map(render_line_text)
            .collect::<Vec<_>>()
            .join("\n")
    }

    #[test]
    fn help_screen_lists_sections_keys_and_data() {
        let lines = build_help_lines_for(452_222, 302, 17, 100);
        let text = help_plain_text(&lines);
        assert!(text.contains("452 222"), "article count missing:\n{}", text);
        assert!(text.contains("302"), "schematic count missing:\n{}", text);
        assert!(text.contains("17"), "process count missing:\n{}", text);
        assert!(
            text.contains(env!("CARGO_PKG_VERSION")),
            "version missing:\n{}",
            text
        );
        for section in [
            "НАЗНАЧЕНИЕ",
            "РАСКЛАДКА КЛАВИАТУРЫ",
            "СТАТЬЯ",
            "ПОИСК",
            "СХЕМА",
            "ХРОНОЛОГИЯ",
            "ТЕХПРОЦЕСС",
            "СПРАВКА",
            "КОМАНДЫ CLI",
        ] {
            assert!(
                text.contains(section),
                "section {:?} missing:\n{}",
                section,
                text
            );
        }
        for needle in [
            "F1", "PgDn", "Ctrl+U", "Backspace", "раскладк", "--stats", "--search", "--find",
            "--schematics", "--dump", "--export", "--embedded", "--version",
        ] {
            assert!(
                text.contains(needle),
                "help must mention {:?}:\n{}",
                needle,
                text
            );
        }
    }

    #[test]
    fn help_screen_wraps_for_narrow_terminal() {
        let lines = build_help_lines_for(452_222, 302, 0, 40);
        assert!(!lines.is_empty());
        let text = help_plain_text(&lines);
        assert!(text.contains("КОМАНДЫ CLI"));
        assert!(text.contains("--schematics"));
    }

    fn empty_test_db() -> WikiDb {
        WikiDb {
            entities: HashMap::new(),
            all_ids: Vec::new(),
            rich_ids: Vec::new(),
            name_index: HashMap::new(),
            all_names_sorted: Vec::new(),
            facts: HashMap::new(),
            links: HashMap::new(),
            incoming: HashMap::new(),
            prop_names: HashMap::new(),
            rel_names: HashMap::new(),
            timeline: HashMap::new(),
            timeline_sorted: Vec::new(),
            schematics: HashMap::new(),
            processes: HashMap::new(),
            data_dir: PathBuf::new(),
            embedded: false,
        }
    }

    #[test]
    fn help_opens_and_closes_via_keys() {
        let mut app = App::new(empty_test_db());
        assert_eq!(app.mode, Mode::Article);

        app.handle_key(KeyCode::Char('h'), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Help);
        app.handle_key(KeyCode::Esc, KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Article);

        app.handle_key(KeyCode::Char('H'), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Help);
        app.handle_key(KeyCode::Char('h'), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Article);

        app.handle_key(KeyCode::F(1), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Help);
        app.handle_key(KeyCode::F(1), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Article);

        app.handle_key(KeyCode::Char('h'), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Help);
        app.handle_key(KeyCode::Enter, KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Article);

        // Russian layout: р/Р normalize to h.
        app.handle_key(KeyCode::Char('р'), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Help);
        app.handle_key(KeyCode::Char('р'), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Article);

        app.handle_key(KeyCode::Char('Р'), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Help);
        app.handle_key(KeyCode::Char('Р'), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Article);

        // Q quits from help, matching other sub-modes.
        app.handle_key(KeyCode::Char('h'), KeyModifiers::NONE);
        app.handle_key(KeyCode::Char('q'), KeyModifiers::NONE);
        assert!(app.quit);
    }

    #[test]
    fn help_scrolls_and_clamps() {
        let mut app = App::new(empty_test_db());
        app.handle_key(KeyCode::F(1), KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Help);

        app.handle_key(KeyCode::Down, KeyModifiers::NONE);
        assert_eq!(app.scroll, 1);
        app.handle_key(KeyCode::PageDown, KeyModifiers::NONE);
        assert_eq!(app.scroll, 11);
        app.handle_key(KeyCode::PageUp, KeyModifiers::NONE);
        assert_eq!(app.scroll, 1);
        app.handle_key(KeyCode::Up, KeyModifiers::NONE);
        assert_eq!(app.scroll, 0);
        app.handle_key(KeyCode::Down, KeyModifiers::NONE);
        app.handle_key(KeyCode::Home, KeyModifiers::NONE);
        assert_eq!(app.scroll, 0);
        app.handle_key(KeyCode::End, KeyModifiers::NONE);
        assert!(app.scroll > 0);

        app.handle_key(KeyCode::Esc, KeyModifiers::NONE);
        assert_eq!(app.mode, Mode::Article);
        assert_eq!(app.scroll, 0);
    }
}

use bytes::Bytes;

static ENTITIES: &[u8] = include_bytes!("../../data/entities.parquet");
static PROPERTIES: &[u8] = include_bytes!("../../data/properties.parquet");
static RELATION_TYPES: &[u8] = include_bytes!("../../data/relation_types.parquet");
static FACTS: &[u8] = include_bytes!("../../data/facts.parquet");
static LINKS: &[u8] = include_bytes!("../../data/links.parquet");
static TIMELINE: &[u8] = include_bytes!("../../data/timeline.parquet");
static SCHEMATICS: &[u8] = include_bytes!("../../data/schematics.parquet");
static PROCESS_STEPS: &[u8] = include_bytes!("../../data/process_steps.parquet");

pub fn read(name: &str) -> Option<Bytes> {
    let data: &'static [u8] = match name {
        "entities.parquet" => ENTITIES,
        "properties.parquet" => PROPERTIES,
        "relation_types.parquet" => RELATION_TYPES,
        "facts.parquet" => FACTS,
        "links.parquet" => LINKS,
        "timeline.parquet" => TIMELINE,
        "schematics.parquet" => SCHEMATICS,
        "process_steps.parquet" => PROCESS_STEPS,
        _ => return None,
    };
    Some(Bytes::from_static(data))
}

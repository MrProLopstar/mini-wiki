$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$log = "data/overnight_latin.log"
"=== overnight latin search $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $log -Encoding utf8 -Append

# Cyrillic candidates are already cached; this pass only hits the rest.
python pipeline/enrich_content.py --mode search --candidates-file data/content_candidates_weak.json.gz --delay 0.8 *>&1 | Tee-Object -FilePath $log -Append
python pipeline/enrich_content.py --mode apply --candidates-file data/content_candidates_weak.json.gz *>&1 | Tee-Object -FilePath $log -Append
python pipeline/update_content_summary.py *>&1 | Tee-Object -FilePath $log -Append

"=== overnight latin finished $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $log -Encoding utf8 -Append


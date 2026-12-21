$env:PYTHONIOENCODING = "utf-8"
[Console]::OutputEncoding = [Text.Encoding]::UTF8

$log = "data/overnight_search.log"
"=== overnight search restarted $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $log -Encoding utf8 -Append

python pipeline/enrich_content.py --mode search --candidates-file data/content_candidates_weak_cyr.json.gz --delay 1.0 *>&1 | Tee-Object -FilePath $log -Append
python pipeline/enrich_content.py --mode apply --candidates-file data/content_candidates_weak.json.gz *>&1 | Tee-Object -FilePath $log -Append

"=== overnight search finished $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') ===" | Out-File -FilePath $log -Encoding utf8 -Append


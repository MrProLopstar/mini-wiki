@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Mini-Wiki (Standalone Native Engine)
mini-wiki.exe data

@echo off
chcp 65001 >nul
title Dong bo du lieu cho GitHub Pages
cd /d "%~dp0"

echo ============================================================
echo   CHUAN BI DU LIEU CHO GITHUB PAGES CONG CONG
echo ============================================================
echo.
python build_github_pages.py
echo.
echo ============================================================
echo   DA SAN SANG!
echo   Ban chi can chay:
echo     git add .
echo     git commit -m "Cap nhat du lieu"
echo     git push
echo ============================================================
echo.
pause

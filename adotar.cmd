@echo off
REM Aplica o metarepo-kit no metarepo que voces ja tem e traz o pipflow junto. Tudo numa branch, nada e enviado.
setlocal
cd /d "%~dp0"
echo.
echo === metarepo: adotar o kit ===
echo.
set /p METAREPO=Pasta do metarepo da empresa (ex.: C:\dev\metarepo): 
set /p PIPFLOW=URL ou pasta do pipflow (Enter para pular): 
set PASTA=
if not "%PIPFLOW%"=="" set /p PASTA=Subpasta das skills dentro do pipflow (Enter = procurar no repo todo): 
echo.
set PY=python
where python >nul 2>nul || set PY=py -3
if "%PIPFLOW%"=="" (
  %PY% "%~dp0tools\run.py" adotar "%METAREPO%"
) else (
  %PY% "%~dp0tools\run.py" adotar "%METAREPO%" --pipflow "%PIPFLOW%" --pasta-skills "%PASTA%"
)
echo.
pause

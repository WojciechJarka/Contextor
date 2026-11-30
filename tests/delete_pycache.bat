@echo off
cd /d "%~dp0"

for /d /r %%D in (*pycache*) do (
    if exist "%%D" (
        echo Usuwanie: "%%D"
        rd /s /q "%%D"
    )
)

echo.
echo Zakonczono czyszczenie.
pause
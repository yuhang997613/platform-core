@echo off
rem ============================================================
rem  ws - Weave OS unified launcher (Windows)
rem    ws                 Weave OS REPL terminal (interactive shell)
rem    ws -desktop        zhi-xia desktop (WSO web UI) http://127.0.0.1:8765
rem    ws -agent-desktop  Weave OS Agent web desktop   http://127.0.0.1:8770
rem    ws -a2ui           A2UI console + iframe embed   http://127.0.0.1:8766
rem    ws -ai <text>      one-shot local model query
rem    ws -bare           bare-metal kernel shell (qemu curses, needs WSL)
rem    ws -status         environment self-check
rem    ws -stop           stop servers on 8765 / 8766 / 8770
rem    ws -help           this help
rem
rem  The server runs in THIS window (so Ctrl-C stops it and errors stay
rem  visible); a detached helper waits for the port to accept connections
rem  and only then opens the browser - the WSO desktop needs 30-60s to boot
rem  (its import chain pulls torch), which is why an immediate browser open
rem  used to show a dead page.
rem ============================================================
setlocal enabledelayedexpansion
set "WEAVE_ROOT=%~dp0.."
if not exist "%WEAVE_ROOT%\weave_summer_os" set "WEAVE_ROOT=C:\Users\lenovo\WorkBuddy\Claw\brain\WeaveSummer"
set "KMP_DUPLICATE_LIB_OK=TRUE"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"
set "PYTHONPATH=%WEAVE_ROOT%\weave_os_agent\src"
set "WSBOOT=240"
set "WSWAITCMD=-m weave_os_agent.tools.wait_port"
rem --- pick an interpreter that really has the web deps ---
set "WSPY="
where python >nul 2>nul && python -c "import fastapi,uvicorn" >nul 2>nul && set "WSPY=python"
if not defined WSPY ( where py >nul 2>nul && py -3 -c "import fastapi,uvicorn" >nul 2>nul && set "WSPY=py -3" )
if not defined WSPY ( where python >nul 2>nul && set "WSPY=python" )
if not defined WSPY ( where py >nul 2>nul && set "WSPY=py -3" )
if not defined WSPY (
  echo [ws] ERROR: no Python in PATH.
  echo [ws] Install Python 3.11+ or fix PATH, then retry.
  pause
  exit /b 9009
)
if "%1"=="-help" goto :help
if "%1"=="--help" goto :help
if "%1"=="/?" goto :help
if "%1"=="-h" goto :help
if "%1"=="-status" goto :status
if "%1"=="-stop" goto :stop
if "%1"=="-desktop" goto :desktop
if "%1"=="-agent-desktop" goto :agentdesktop
if "%1"=="-a2ui" goto :a2ui
if "%1"=="-bare" goto :bare
if "%1"=="-ai" goto :ai
if not "%1"=="" (
  echo [ws] unknown option: %1
  echo.
  goto :help
)
goto :shell

:help
echo [ws] Weave OS launcher   root: %WEAVE_ROOT%
echo [ws] python: %WSPY%
echo.
echo   ws                 interactive Weave OS shell (REPL)
echo   ws -desktop        zhi-xia desktop (WSO web UI) http://127.0.0.1:8765
echo   ws -agent-desktop  Weave OS Agent web desktop   http://127.0.0.1:8770
echo   ws -a2ui           A2UI console + iframe embed   http://127.0.0.1:8766
echo   ws -ai ^<text^>      one-shot local model query
echo   ws -bare           bare-metal kernel shell (qemu curses, needs WSL)
echo   ws -status         environment self-check
echo   ws -stop           stop servers on 8765 / 8766 / 8770
exit /b 0

:status
echo [ws] root      : %WEAVE_ROOT%
echo [ws] python    : %WSPY%
%WSPY% -c "import sys;print('[ws] version   :',sys.version.split()[0]);print('[ws] exe       :',sys.executable)"
cd /d "%WEAVE_ROOT%"
%WSPY% -c "import importlib.util as u;print('[ws] weave_summer_os :', 'OK' if u.find_spec('weave_summer_os') else 'MISSING');print('[ws] fastapi/uvicorn :', 'OK' if (u.find_spec('fastapi') and u.find_spec('uvicorn')) else 'MISSING')"
%WSPY% -c "import importlib.util as u;print('[ws] weave_os_agent  :', 'OK' if u.find_spec('weave_os_agent.tools.wait_port') else 'src/ (PYTHONPATH=src needed)')"
echo [ws] ports     : 8765 zhi-xia desktop / 8766 a2ui / 8770 agent desktop / 11434 ollama
for %%P in (8765 8766 8770 11434) do (
  netstat -ano | findstr /c:":%%P " | findstr /c:"LISTENING" >nul && echo [ws]   port %%P : LISTENING || echo [ws]   port %%P : free
)
exit /b 0

:stop
echo [ws] stopping servers on 8765 / 8766 / 8770 ...
powershell -NoProfile -Command "foreach($p in 8765,8766,8770){ $c=Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue; if($c){ $c.OwningProcess | Select-Object -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue; Write-Host ('[ws] stopped pid ' + $_) } } else { Write-Host ('[ws] port ' + $p + ' was free') } }"
exit /b 0

:busy
rem %1 = port. errorlevel 0 = something is already listening there.
netstat -ano | findstr /c:":%1 " | findstr /c:"LISTENING" >nul
exit /b %ERRORLEVEL%

:opener
rem %1 = port, %2 = boot budget (s), %3 = url to open once ready
start /b "" cmd /c "%WSPY% -m weave_os_agent.tools.wait_port --port %1 --timeout %2 --url %3 --open"
exit /b 0

:desktop
call :busy 8765
if not errorlevel 1 (
  echo [ws] port 8765 is already serving - reusing it.
  start "" http://127.0.0.1:8765/
  exit /b 0
)
echo [ws] starting zhi-xia desktop (cold boot ~30-60s; the browser opens automatically when it is up)
echo [ws] press Ctrl-C in this window to stop the server
call :opener 8765 %WSBOOT% http://127.0.0.1:8765/
cd /d "%WEAVE_ROOT%"
%WSPY% -m weave_summer_os.dashboard.os_desktop --no-open %2 %3 %4 %5
exit /b %ERRORLEVEL%

:agentdesktop
call :busy 8770
if not errorlevel 1 (
  echo [ws] port 8770 is already serving - reusing it.
  start "" http://127.0.0.1:8770/
  exit /b 0
)
echo [ws] starting Weave OS Agent web desktop (browser opens automatically when it is up)
echo [ws] press Ctrl-C in this window to stop the server
call :opener 8770 120 http://127.0.0.1:8770/
cd /d "%WEAVE_ROOT%\weave_os_agent"
%WSPY% run_desktop.py --no-browser %2 %3 %4 %5
exit /b %ERRORLEVEL%

:a2ui
rem A2UI panel runs on 8766 so it never collides with the zhi-xia desktop on 8765.
call :busy 8766
if not errorlevel 1 (
  echo [ws] port 8766 is already serving - reusing it.
  start "" http://127.0.0.1:8766/
  exit /b 0
)
echo [ws] starting A2UI console on 8766 (embed page /weave-desktop proxies to the agent desktop on 8770)
echo [ws] press Ctrl-C in this window to stop the server
call :opener 8766 120 http://127.0.0.1:8766/
cd /d "%WEAVE_ROOT%\weave_os_agent"
%WSPY% run_server.py 8766
exit /b %ERRORLEVEL%

:bare
echo [ws] bare-metal kernel shell (qemu curses: help/status/kuramoto/tick/echo)
wsl -e bash -c "cd /mnt/c/Users/lenovo/WorkBuddy/Claw/brain/WeaveSummer/weave_os_kernel && make all >/dev/null 2>&1 && exec qemu-system-i386 -kernel weave_os_kernel.elf -display curses -no-reboot"
if errorlevel 1 echo [ws] -bare failed (needs WSL + qemu-system-i386 + make).
exit /b %ERRORLEVEL%

:ai
if "%2"=="" (
  echo [ws] usage: ws -ai ^<your question^>
  exit /b 2
)
cd /d "%WEAVE_ROOT%"
%WSPY% -m weave_summer_os.run_os --no-tick --batch "/ai %2 %3 %4 %5 %6 %7 %8 %9"
exit /b %ERRORLEVEL%

:shell
echo [ws] Weave OS shell   root: %WEAVE_ROOT%
echo [ws] type 'help' for commands, 'exit' to quit.
cd /d "%WEAVE_ROOT%"
%WSPY% -m weave_summer_os.run_os %*
set "WSRC=%ERRORLEVEL%"
if not "%WSRC%"=="0" (
  echo.
  echo [ws] shell exited with code %WSRC% - see the error above.
  pause
)
exit /b %WSRC%

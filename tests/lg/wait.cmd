@if "%2"=="--device-auth" goto dev
@echo Starting local login server on http://localhost:1455.
@echo https://auth.openai.com/oauth/authorize?x=1
@ping -n 60 127.0.0.1 >nul
@exit /b 0
:dev
@echo 1. Open this link in your browser and sign in to your account
@echo    https://auth.openai.com/codex/device
@echo 2. Enter this one-time code (expires in 15 minutes)
@echo    ABCD-12EFG
@ping -n 60 127.0.0.1 >nul
@exit /b 0

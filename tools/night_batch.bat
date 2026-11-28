@echo off
rem One-time overnight image generation for Ren Sensei (scheduled task RenSensei_HF_2250)
cd /d D:\ren_sensei
D:\ren_sensei\.pyenv\python.exe -I D:\ren_sensei\tools\night_batch.py >> D:\ren_sensei\out\night_batch_console.log 2>&1

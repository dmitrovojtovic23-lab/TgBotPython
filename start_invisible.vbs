Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\Дмитро\.gemini\antigravity\scratch\telegram_ai_bot"
WshShell.Run """C:\Users\Дмитро\AppData\Local\Programs\Python\Python313\pythonw.exe"" main.py", 0, False

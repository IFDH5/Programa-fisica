Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
exe = base & "\distribucion\Fisica IA\Fisica IA.exe"
python = base & "\.venv\Scripts\pythonw.exe"
If fso.FileExists(python) And fso.FileExists(base & "\app_escritorio.py") Then
    shell.Run Chr(34) & python & Chr(34) & " " & Chr(34) & base & "\app_escritorio.py" & Chr(34), 1, False
ElseIf fso.FileExists(exe) Then
    shell.Run Chr(34) & exe & Chr(34), 1, False
Else
    python = "pythonw.exe"
    shell.Run Chr(34) & python & Chr(34) & " " & Chr(34) & base & "\app_escritorio.py" & Chr(34), 1, False
End If

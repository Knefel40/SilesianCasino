Option Explicit

Dim shell, fso, scriptPath, command
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptPath = fso.BuildPath(fso.GetParentFolderName(WScript.ScriptFullName), "casino.py")

On Error Resume Next
command = "pyw """ & scriptPath & """"
shell.Run command, 0, False
If Err.Number <> 0 Then
    Err.Clear
    command = "pythonw """ & scriptPath & """"
    shell.Run command, 0, False
End If

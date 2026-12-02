' 静默启动抖音下载器（不显示任何命令行窗口）
' 优先使用项目虚拟环境中的 pythonw.exe，若不存在则回退系统 PATH 中的 uv

Dim WshShell, fso, projectDir, pythonExe, launcherPy

Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

projectDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonExe = projectDir & "\.venv\Scripts\pythonw.exe"
launcherPy = projectDir & "\launcher.py"

If fso.FileExists(pythonExe) Then
    WshShell.Run Chr(34) & pythonExe & Chr(34) & " " & Chr(34) & launcherPy & Chr(34), 0, False
Else
    WshShell.Run "uv run python " & Chr(34) & launcherPy & Chr(34), 0, False
End If

Set WshShell = Nothing
Set fso = Nothing

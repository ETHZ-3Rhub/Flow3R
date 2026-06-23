@echo off
setlocal
cd /d "%~dp0"

call :uic MainWindow main_window
call :uic RecordingControlsWidget recording_controls_widget
call :uic SourceListDialog source_list_dialog
call :uic GroupListDialog group_list_dialog
call :uic GroupEditDialog group_edit_dialog
call :uic PipelineAssignmentDialog pipeline_assignment_dialog
call :uic PipelineListDialog pipeline_list_dialog
call :uic PlaceholderEditDialog placeholder_edit_dialog
call :uic PlaceholderListDialog placeholder_list_dialog

exit /b %ERRORLEVEL%

:uic
echo Compiling %1.ui...
uv run pyside6-uic "src/flow3r/app/ui/%1.ui" -o "src/flow3r/app/layout/%2.py"
if errorlevel 1 exit /b %ERRORLEVEL%
exit /b 0
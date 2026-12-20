# Direct Develop adjustments for Loupedeck+

This fork adds 45 keyboard actions for 15 adjustments. Each direction
takes one step and a press restores the slider default. White balance
resets use the camera-aware controls. The keys go through the normal
Develop callbacks, so processing, history and sidecar writes use the
same paths as a slider drag. Editing is limited to global Develop.
A sheet, active tool, mask, text field or other view must keep the
controller from changing the photograph.

The Loupedeck profile sends Windows keyboard shortcuts. Exposure down
uses Shift+F16 because Ctrl+Shift+F1 can open Directory Opus Task Manager.
The two extra assignments are Fn+Exposure for midtones and Fn+D1 for
vignette amount. The eight color wheels and local mask adjustments are
outside this implementation.

On Windows only, naming the executable greycard-loupedeck-test.exe
selects a private data directory next to the program at startup.
The ordinary executable continues to use the existing user data.
The integration tests in keys/tests.rs exercise Slint events, slider
limits, reset callbacks, white balance and the editing guards.

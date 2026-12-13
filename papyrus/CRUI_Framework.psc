ScriptName CRUI_Framework Native Hidden
{Cleanroom UI's framework itself, from CleanroomUI.dll. See docs/spin_offs.md#framework-rules}

Int Function GetVersion() Global Native
{The framework's version, raised whenever a native, event or rule changes: check it is at least the one you built against. 0 without CleanroomUI.dll (the call fails).}

Bool Function Invoke(String asMenu, String asPath, Var[] akArgs) Global Native
{Call function asPath (e.g. "root1.Open") of open menu asMenu's movie with akArgs: Bool, Int, Float and String values and arrays of them, as F4SE's UI.Invoke passes them (anything else arrives undefined). It runs on the UI thread a moment later, calls in order, so it gives no result; True once queued. Use it in place of UI.Invoke, which runs the movie on the script's thread and can crash the game. Framework version 18. See docs/spin_offs.md#ui-calls}

Bool Function Set(String asMenu, String asPath, Var akValue) Global Native
{Set variable asPath (e.g. "root1.visible") of open menu asMenu's movie to akValue, as Invoke runs; in place of F4SE's UI.Set. Framework version 18.}

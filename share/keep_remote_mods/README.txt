KEEP REMOTE MODS for Dirt Town
==============================

When you join someone's multiplayer game, Dirt Town downloads the host's mods and then
deletes them when you close the game, so you download them all again next time.

This keeps a copy of each downloaded mod in your mods folder. The next time you join,
the game sees you already have the same mod and skips the download.

HOW TO USE
1. Unzip this folder anywhere, for example your Documents folder.
2. Start the game with "Start Dirt Town (keep remote mods).cmd" instead of your
   normal Steam shortcut. It starts Dirt Town and runs quietly in the background.
3. Join a multiplayer game as usual. Once the downloads finish, the mods are kept.
4. It stops by itself when you close the game.

The first time you run it, Windows may warn you about the file. Click "More info",
then "Run anyway".

GOOD TO KNOW
- Nothing is deleted. If you already had a different copy of the same mod, your old
  copy is moved to:  %APPDATA%\Dirt Town\keep_remote_mods\backup\
  To undo it, move that folder back into your mods folder and remove the new one.
- A log of everything it did is in:  %APPDATA%\Dirt Town\keep_remote_mods\keep_remote_mods.log
- Kept mods also load when you play on your own. A kept Workshop mod won't update from
  the Workshop until you join a game that has a newer version.
- If you make or edit your own mods, open keep_remote_mods.ps1 in Notepad and list
  their ids on the $ProtectIds line, so a host's copy never replaces yours.
  Example:  $ProtectIds = @("my_dozer", "my_truck")

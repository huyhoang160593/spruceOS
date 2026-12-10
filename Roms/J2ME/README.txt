J2ME (Java ME) phone games run on the FreeJ2ME-Plus core, which is a wrapper
around a real Java runtime. Neither one ships with spruce - together they are
about 35MB to download - so both come from the Game Nursery.

To install:

  1. Open Game Nursery from the Apps menu. It needs WiFi.
  2. Pick J2ME, then FreeJ2ME.
  3. Let it download and install.

That puts the core and the Java runtime on the card, along with three free
games to start with: Bomber 2, jtris and Crossword Solver.

Until the runtime is installed, J2ME does not appear in the game list at all.
That is deliberate, not a fault.

Once it is installed, copy .jar or .kjx midlets into this folder.

These games were written for dozens of different phone screens. If a game is
cut off, squashed, or tiny, set Core Options > Phone Resolution to the size the
game expects - 176x208 and 240x320 cover most of them - and restart the game.
Core Options > Phone Key Layout does the same job for games that ignore the
controls: Nokia and Siemens layouts are the common ones.

Java is heavier than a normal emulator core, so expect a few seconds of black
screen while the runtime starts, and expect the Miyoo Mini to be slower at it
than everything else.

If a .jar has no picture of its own in the game list, spruceOS uses the icon
packed inside the .jar itself, when the game has one. These icons are usually
very small and low-resolution, so they get stretched to fit the tile and may
look soft or blocky.

A picture you provide always wins over that extracted icon. That includes
images in the Imgs folder and images from a scraped gamelist, both of which
spruceOS still prefers.

Savestate screenshots are ignored for .jar games in this system. The core has
no savestate support, so a savestate screenshot can be a black image, which
would otherwise cover the icon or the artwork. Any savestate files already on
your card are left exactly as they are.

A .jar with no embedded icon simply shows the usual placeholder picture.

Icon extraction currently works for .jar only. .jad and .kjx games get no
extracted icon; .kjx games still launch as before.

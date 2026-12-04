# Inset as slices

In Edit / Face mode (3), select one convex brush face and press P, or choose
Inset in the right-click menu. Move the mouse to set border width, or type a
width in map units. Mouse widths follow the grid; hold Shift for unsnapped widths.
Enter or left-click commits; Escape cancels. One undo reverses the complete inset.

Inset partitions the selected brush through its full depth along the face normal.
It creates a separate center and separate convex border brushes, preserving the
original volume. The center does not extend to the original outside perimeter.
Border corner divisions follow sequential slices rather than requiring miters.
Original faces retain their material/UV mappings; new internal faces inherit the
selected face's material. Select the border faces with Shift-click, then use E to
raise walls while leaving the center floor intact.

This version operates on one face, not a region spanning multiple brushes.
Nonconvex regions, cut-created faces without source geometry, and widths that
collapse the center are not supported. No geometry is changed for invalid widths.

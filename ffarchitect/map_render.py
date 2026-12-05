"""Small region uploads for the editor's Tk photos."""
from PIL import ImageTk

CHUNK_TILES = 16


def chunk_key(x, y):
    return x // CHUNK_TILES, y // CHUNK_TILES


def chunk_bounds(key, width, height):
    x,y = key[0]*CHUNK_TILES,key[1]*CHUNK_TILES
    return x,y,min(width,x+CHUNK_TILES),min(height,y+CHUNK_TILES)


def upload_region(photo, image, x, y, master):
    """Replace exactly one region, including fully transparent pixels.

    Tk's default overlay rule would retain old transparent overlay marks.
    The set rule replaces them. Keep the temporary photo alive for the
    synchronous Tcl copy, then allow it to be reclaimed.
    """
    patch=ImageTk.PhotoImage(image,master=master)
    photo.tk.call(str(photo),"copy",str(patch),"-to",int(x),int(y),
                  "-compositingrule","set")

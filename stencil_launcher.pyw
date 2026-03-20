"""Small Tkinter launcher for the stencil converter.

This wrapper makes the converter easier to use as a desktop utility by
letting the user pick an image file and showing simple dialogs.
"""

from pathlib import Path
import sys
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox

from stencil_convert import convert_file


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}


def app_dir():
    """Return the folder that should be scanned for images and outputs."""
    # In a PyInstaller exe, use the executable folder.
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def select_input_file(root):
    """Open a file picker so the user can choose any supported image on disk."""
    file_path = filedialog.askopenfilename(
        parent=root,
        title="Choose Image",
        initialdir=app_dir(),
        filetypes=[
            ("Image files", "*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff"),
            ("All files", "*.*"),
        ],
    )
    if not file_path:
        return None
    return Path(file_path)


def validate_input_file(path):
    """Check whether the chosen path exists and looks like a supported image file."""
    if path is None:
        return "No file selected."
    if not path.exists() or not path.is_file():
        return f"Selected file was not found:\n{path}"
    if path.suffix.lower() not in IMAGE_EXTS:
        return "Selected file is not a supported image format."
    return None


def show_conversion_error(exc):
    """Show a user-focused error message for expected conversion failures."""
    if isinstance(exc, FileNotFoundError):
        messagebox.showerror("Stencil Converter", f"Input file was not found.\n\n{exc}")
        return
    if isinstance(exc, PermissionError):
        messagebox.showerror(
            "Stencil Converter",
            "Permission denied while reading the image or writing the output files.\n\n"
            "Try closing any app that has the file open, or choose a different folder.",
        )
        return
    if isinstance(exc, OSError):
        messagebox.showerror(
            "Stencil Converter",
            f"The selected file could not be processed as an image.\n\n{exc}",
        )
        return

    # Keep the traceback for genuinely unexpected failures so packaged builds remain diagnosable.
    messagebox.showerror("Stencil Converter", f"Error:\n{exc}\n\n{traceback.format_exc()}")


def main():
    """Desktop entry point that coordinates file selection and conversion messages."""
    # Create a hidden root window so dialogs can be shown without a full main window.
    root = tk.Tk()
    root.withdraw()

    try:
        # Let the user pick any supported image file instead of forcing everything into the app folder.
        selected = select_input_file(root)
        validation_error = validate_input_file(selected)
        if validation_error:
            messagebox.showinfo("Stencil Converter", validation_error)
            return

        # Run the conversion and summarize the generated file names.
        out_png, out_jpg = convert_file(selected)
        messagebox.showinfo(
            "Stencil Converter",
            f"Done.\n\nInput: {selected.name}\nPNG: {out_png}\nJPG: {out_jpg}",
        )
    except Exception as exc:
        show_conversion_error(exc)
    finally:
        root.destroy()


if __name__ == "__main__":
    main()

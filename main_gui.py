import tkinter as tk
from tkinter import filedialog
from tkinter import messagebox
import subprocess
import os

# ==========================================================
# MAIN WINDOW
# ==========================================================

root = tk.Tk()

root.title("GST GSTR-2B Reconciliation")

root.geometry("700x500")

root.configure(bg="#F5F5F5")

# ==========================================================
# VARIABLES
# ==========================================================

pr_file_path = tk.StringVar()

gstr2b_file_path = tk.StringVar()

# ==========================================================
# BROWSE PURCHASE REGISTER
# ==========================================================

def browse_pr_file():

    file_path = filedialog.askopenfilename(
        title="Select Purchase Register",
        filetypes=[
            ("Excel Files", "*.xlsx *.xls *.csv")
        ]
    )

    if file_path:
        pr_file_path.set(file_path)

# ==========================================================
# BROWSE GSTR2B
# ==========================================================

def browse_gstr2b_file():

    file_path = filedialog.askopenfilename(
        title="Select GSTR2B File",
        filetypes=[
            ("Excel Files", "*.xlsx *.xls *.csv")
        ]
    )

    if file_path:
        gstr2b_file_path.set(file_path)

# ==========================================================
# RUN RECONCILIATION
# ==========================================================

def run_reconciliation():

    pr_file = pr_file_path.get()

    gstr2b_file = gstr2b_file_path.get()

    if not pr_file or not gstr2b_file:

        messagebox.showerror(
            "Error",
            "Please select both files"
        )

        return

    try:

        status_label.config(
            text="Running reconciliation..."
        )

        root.update()

        output_file = "reconciliation_output.xlsx"

        # ==================================================
        # COMMAND
        # ==================================================

        command = [
            "python",
            "gst_reconciliation.py",
            pr_file,
            gstr2b_file,
            "-o",
            output_file
        ]

        # ==================================================
        # RUN ENGINE WITHOUT BLACK CMD WINDOW
        # ==================================================

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        # ==================================================
        # SUCCESS
        # ==================================================

        if result.returncode == 0:

            status_label.config(
                text="Reconciliation Completed Successfully",
                fg="green"
            )

            messagebox.showinfo(
                "Success",
                f"Output Generated:\n{output_file}"
            )

            # Open current folder
            os.startfile(os.getcwd())

        else:

            status_label.config(
                text="Error occurred",
                fg="red"
            )

            messagebox.showerror(
                "Error",
                result.stderr
            )

    except Exception as e:

        messagebox.showerror(
            "Error",
            str(e)
        )

# ==========================================================
# TITLE
# ==========================================================

heading = tk.Label(
    root,
    text="GST GSTR-2B Reconciliation Tool",
    font=("Arial", 20, "bold"),
    bg="#F5F5F5",
    fg="#1E3A5F"
)

heading.pack(pady=20)

# ==========================================================
# PURCHASE REGISTER SECTION
# ==========================================================

pr_frame = tk.Frame(
    root,
    bg="#F5F5F5"
)

pr_frame.pack(pady=15)

pr_label = tk.Label(
    pr_frame,
    text="Purchase Register:",
    font=("Arial", 12),
    bg="#F5F5F5"
)

pr_label.pack(side=tk.LEFT, padx=10)

pr_entry = tk.Entry(
    pr_frame,
    textvariable=pr_file_path,
    width=50
)

pr_entry.pack(side=tk.LEFT, padx=10)

pr_button = tk.Button(
    pr_frame,
    text="Browse",
    command=browse_pr_file,
    bg="#4CAF50",
    fg="white",
    width=12
)

pr_button.pack(side=tk.LEFT)

# ==========================================================
# GSTR2B SECTION
# ==========================================================

g2b_frame = tk.Frame(
    root,
    bg="#F5F5F5"
)

g2b_frame.pack(pady=15)

g2b_label = tk.Label(
    g2b_frame,
    text="GSTR2B File:",
    font=("Arial", 12),
    bg="#F5F5F5"
)

g2b_label.pack(side=tk.LEFT, padx=23)

g2b_entry = tk.Entry(
    g2b_frame,
    textvariable=gstr2b_file_path,
    width=50
)

g2b_entry.pack(side=tk.LEFT, padx=10)

g2b_button = tk.Button(
    g2b_frame,
    text="Browse",
    command=browse_gstr2b_file,
    bg="#4CAF50",
    fg="white",
    width=12
)

g2b_button.pack(side=tk.LEFT)

# ==========================================================
# RUN BUTTON
# ==========================================================

run_button = tk.Button(
    root,
    text="Run Reconciliation",
    font=("Arial", 14, "bold"),
    bg="#1E88E5",
    fg="white",
    width=25,
    height=2,
    command=run_reconciliation
)

run_button.pack(pady=30)

# ==========================================================
# STATUS LABEL
# ==========================================================

status_label = tk.Label(
    root,
    text="Ready",
    font=("Arial", 11),
    bg="#F5F5F5",
    fg="green"
)

status_label.pack(pady=10)

# ==========================================================
# FOOTER
# ==========================================================

footer = tk.Label(
    root,
    text="GST Reconciliation Automation Tool",
    font=("Arial", 10),
    bg="#F5F5F5",
    fg="gray"
)

footer.pack(side=tk.BOTTOM, pady=10)

# ==========================================================
# RUN APPLICATION
# ==========================================================

root.mainloop()
import tkinter as tk
from tkinter import ttk

def labeled_entry(parent, text, width=30, show=None):
    frame = ttk.Frame(parent)
    lbl = ttk.Label(frame, text=text, width=18, anchor='w')
    ent = ttk.Entry(frame, width=width, show=show) if show else ttk.Entry(frame, width=width)
    lbl.pack(side='left', padx=4, pady=2)
    ent.pack(side='left', padx=4, pady=2, fill='x', expand=True)
    return frame, ent

def tree_with_scroll(parent, columns, headings=None, height=10):
    container = ttk.Frame(parent)
    tree = ttk.Treeview(container, columns=columns, show='headings', height=height)
    vsb = ttk.Scrollbar(container, orient='vertical', command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    tree.grid(row=0, column=0, sticky='nsew')
    vsb.grid(row=0, column=1, sticky='ns')
    container.grid_columnconfigure(0, weight=1)
    container.grid_rowconfigure(0, weight=1)

    if headings:
        for col, hd in zip(columns, headings):
            tree.heading(col, text=hd)
            tree.column(col, width=120, anchor='center')
    return container, tree

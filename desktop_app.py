from __future__ import annotations

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
from pathlib import Path

from deargormint.models import ProtestRateCard, RideSummary
from deargormint.session import RideSessionController
from deargormint.store import RideStore


CANVAS = "#f4efe3"
PAPER = "#fffdf7"
INK = "#171711"
MUTED = "#777366"
RED = "#b63a32"


def rupees(amount: int) -> str:
    return f"₹{amount:,}"


def duration(seconds: float) -> str:
    total = int(seconds)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def distance(meters: float) -> str:
    if meters < 1000:
        return f"{int(round(meters))} m"
    return f"{meters / 1000:.1f} km"


class DearGormintApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Dear Gormint Desktop")
        self.geometry("720x760")
        self.configure(bg=CANVAS)
        self.store = RideStore()
        self.session = RideSessionController(self.store)

        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TNotebook", background=CANVAS, borderwidth=0)
        style.configure("TNotebook.Tab", background=PAPER, foreground=INK, padding=(18, 10))
        style.map("TNotebook.Tab", background=[("selected", INK)])
        style.configure("TFrame", background=CANVAS)
        style.configure("Card.TFrame", background=PAPER)
        style.configure("TLabel", background=CANVAS, foreground=INK)
        style.configure("Card.TLabel", background=PAPER, foreground=INK)
        style.configure("Title.TLabel", background=CANVAS, foreground=INK, font=("Segoe UI", 24, "bold"))
        style.configure("Primary.TButton", font=("Segoe UI", 11, "bold"), foreground="#ffffff")

        self.notebook = ttk.Notebook(self)
        self.notebook.pack(fill="both", expand=True)
        self.home = ttk.Frame(self.notebook)
        self.history = ttk.Frame(self.notebook)
        self.recording = ttk.Frame(self.notebook)
        self.notebook.add(self.home, text="Home")
        self.notebook.add(self.history, text="History")

        self.build_home()
        self.build_history()
        self.build_recording()
        self.refresh_timer()

    def card(self, parent) -> ttk.Frame:
        card = ttk.Frame(parent, style="Card.TFrame", padding=18)
        card.configure(relief="flat")
        return card

    def build_home(self) -> None:
        container = ttk.Frame(self.home, padding=24)
        container.pack(fill="both", expand=True)

        ttk.Label(container, text="Dear Gormint", style="Title.TLabel").pack(anchor="w")
        ttk.Label(container, text="Bengaluru", style="TLabel").pack(anchor="w", pady=(0, 20))
        ttk.Label(container, text="The bump bill", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            container,
            text="Bengaluru roads. My lower back says thanks.",
            style="TLabel",
        ).pack(anchor="w", pady=(4, 18))

        receipt = self.card(container)
        receipt.pack(fill="x", pady=(0, 14))
        ttk.Label(receipt, text="ESTIMATED TOTAL", style="Card.TLabel", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.home_total = ttk.Label(receipt, text=rupees(0), style="Card.TLabel", font=("Segoe UI", 30, "bold"))
        self.home_total.pack(anchor="w")
        self.home_summary = ttk.Label(receipt, text="0 rides · 0 jhatkas", style="Card.TLabel")
        self.home_summary.pack(anchor="w")

        start = tk.Button(
            container,
            text="Start Ride",
            command=self.start_ride,
            bg=INK,
            fg="#ffffff",
            activebackground="#34342d",
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI", 12, "bold"),
            height=2,
        )
        start.pack(fill="x", pady=(0, 14))
        self.start_button = start

        ttk.Label(
            container,
            text="Use a vibration-dampening mount. Mount before moving and use the phone only when stopped.",
            style="TLabel",
            wraplength=620,
        ).pack(anchor="w")

    def build_history(self) -> None:
        container = ttk.Frame(self.history, padding=24)
        container.pack(fill="both", expand=True)

        ttk.Label(container, text="History", style="Title.TLabel").pack(anchor="w", pady=(0, 18))
        receipt = self.card(container)
        receipt.pack(fill="x", pady=(0, 14))
        ttk.Label(receipt, text="ALL-TIME BUMP BILL", style="Card.TLabel", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.history_total = ttk.Label(receipt, text=rupees(0), style="Card.TLabel", font=("Segoe UI", 30, "bold"))
        self.history_total.pack(anchor="w")
        self.history_summary = ttk.Label(receipt, text="0 rides · 0 jhatkas", style="Card.TLabel")
        self.history_summary.pack(anchor="w")

        ttk.Label(container, text="Saved rides", style="TLabel", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(10, 8))
        self.history_list = ttk.Frame(container)
        self.history_list.pack(fill="both", expand=True)

    def build_recording(self) -> None:
        container = ttk.Frame(self.recording, padding=24)
        container.pack(fill="both", expand=True)

        header = ttk.Frame(container)
        header.pack(fill="x", pady=(0, 16))
        self.recording_status = ttk.Label(header, text="CALIBRATING", style="TLabel", foreground=RED)
        self.recording_status.pack(side="left")
        self.recording_time = ttk.Label(header, text="00:00", style="TLabel", font=("Segoe UI", 12, "bold"))
        self.recording_time.pack(side="right")

        total = self.card(container)
        total.pack(fill="x", pady=(0, 12))
        ttk.Label(total, text="The bump bill", style="Card.TLabel", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        self.recording_total = ttk.Label(total, text=rupees(0), style="Card.TLabel", font=("Segoe UI", 30, "bold"))
        self.recording_total.pack(anchor="w")

        metrics = self.card(container)
        metrics.pack(fill="x", pady=(0, 12))
        self.recording_distance = ttk.Label(metrics, text="Distance: 0 m", style="Card.TLabel")
        self.recording_distance.pack(anchor="w")
        self.recording_events = ttk.Label(metrics, text="Jhatkas: 0", style="Card.TLabel")
        self.recording_events.pack(anchor="w")

        health = self.card(container)
        health.pack(fill="x", pady=(0, 12))
        self.recording_rate = ttk.Label(health, text="0 Hz", style="Card.TLabel")
        self.recording_rate.pack(anchor="w")
        self.recording_location = ttk.Label(
            health,
            text="Demo motion recording",
            style="Card.TLabel",
        )
        self.recording_location.pack(anchor="w")
        self.recording_acceleration = ttk.Label(health, text="Vertical acceleration: 0.00", style="Card.TLabel")
        self.recording_acceleration.pack(anchor="w")

        stop = tk.Button(
            container,
            text="Stop Ride",
            command=self.stop_ride,
            bg=RED,
            fg="#ffffff",
            relief="flat",
            font=("Segoe UI", 12, "bold"),
            height=2,
        )
        stop.pack(fill="x", side="bottom")

    def start_ride(self) -> None:
        self.session.start_ride()
        self.notebook.add(self.recording, text="Recording")
        self.notebook.select(self.recording)
        self.start_button.configure(state="disabled")

    def stop_ride(self) -> None:
        if not messagebox.askyesno("Stop Ride", "Stop and save this ride?"):
            return
        self.session.stop_ride()

    def refresh_timer(self) -> None:
        self.home_total.configure(text=rupees(self.store.total_claimed))
        self.home_summary.configure(
            text=f"{len(self.store.rides)} rides · {self.store.total_events} jhatkas"
        )
        self.history_total.configure(text=rupees(self.store.total_claimed))
        self.history_summary.configure(
            text=f"{len(self.store.rides)} rides · {self.store.total_events} jhatkas"
        )
        self.build_history_list()

        if self.session.state == "idle" and self.start_button["state"] == "disabled":
            self.start_button.configure(state="normal")
            if str(self.recording) in [str(tab) for tab in self.notebook.tabs()]:
                self.notebook.forget(self.recording)
            self.notebook.select(self.home)

        self.recording_status.configure(
            text="CALIBRATING" if self.session.is_calibrating else "RECORDING",
            foreground=RED,
        )
        self.recording_time.configure(text=duration(self.session.elapsed_time))
        self.recording_total.configure(text=rupees(self.session.protest_total))
        self.recording_distance.configure(text=f"Distance: {distance(self.session.distance_meters)}")
        self.recording_events.configure(text=f"Jhatkas: {len(self.session.events)}")
        self.recording_rate.configure(text=f"{int(round(self.session.estimated_sample_rate))} Hz")
        self.recording_location.configure(text=self.session.location_status_text)
        self.recording_acceleration.configure(
            text=f"Vertical acceleration: {self.session.latest_vertical_acceleration:.2f}"
        )

        if self.session.error_message:
            messagebox.showerror("Dear Gormint", self.session.error_message)
            self.session.error_message = None
        self.after(250, self.refresh_timer)

    def build_history_list(self) -> None:
        for child in self.history_list.winfo_children():
            child.destroy()
        if not self.store.rides:
            ttk.Label(
                self.history_list,
                text="No saved rides",
                style="TLabel",
                font=("Segoe UI", 11, "bold"),
            ).pack(anchor="w")
            ttk.Label(
                self.history_list,
                text="Maybe the roads are fine. We have not checked.",
                style="TLabel",
            ).pack(anchor="w")
            return

        for ride in self.store.rides:
            row = ttk.Frame(self.history_list)
            row.pack(fill="x", pady=4)
            summary = (
                f"{ride.started_at.strftime('%d %b %Y, %H:%M')}  "
                f"{distance(ride.distance_meters)}  "
                f"{len(ride.events)} jhatkas  "
                f"{rupees(ride.protest_total)}"
            )
            ttk.Label(row, text=summary, style="TLabel").pack(side="left", fill="x", expand=True)
            ttk.Button(row, text="View", command=lambda r=ride: self.view_ride(r)).pack(side="left", padx=4)
            ttk.Button(row, text="Delete", command=lambda r=ride: self.delete_ride(r)).pack(side="left")

    def delete_ride(self, ride: RideSummary) -> None:
        if messagebox.askyesno("Delete Ride", "Delete this ride and its raw CSV files?"):
            self.store.delete(ride)
            self.build_history_list()

    def view_ride(self, ride: RideSummary) -> None:
        report_id = f"BLR/{ride.started_at.year}/{str(ride.id)[:6].upper()}"
        message = (
            f"The bike's fine. Thanks for asking.\n\n"
            f"Report ID: {report_id}\n"
            f"Distance: {distance(ride.distance_meters)}\n"
            f"Duration: {duration(ride.duration)}\n"
            f"Jhatkas: {len(ride.events)}\n"
            f"Estimated total: {rupees(ride.protest_total)}\n\n"
            f"Minor: {ride.minor_count} x {rupees(ProtestRateCard.current.minor_amount)}\n"
            f"Major: {ride.major_count} x {rupees(ProtestRateCard.current.major_amount)}\n"
            f"Severe: {ride.catastrophic_count} x {rupees(ProtestRateCard.current.catastrophic_amount)}\n"
        )
        if ride.major_count + ride.catastrophic_count:
            message += f"Bad stretch surcharge: {rupees(ProtestRateCard.current.rider_discomfort_surcharge)}\n"
        messagebox.showinfo("Ride Details", message)


if __name__ == "__main__":
    DearGormintApp().mainloop()

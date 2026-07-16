from pathlib import Path
import matplotlib.pyplot as plt

RATIOS = {
    "MONOBOX": 1.8,
    "DUOBOX": 1.3,
    "TRIOBOX": 0.86
}

def generate_plots(results, kpis):
    save_folder = Path(__file__).parent.parent / "results"

    _plot_battery_states(results, save_folder / "battery_states.png", 'MONOBOX')


def _plot_battery_states(sim_result: dict, save_path: Path | None = None, box_type: str = 'MONOBOX'):
    history_df = sim_result["history_df"]
    fig, ax = plt.subplots(figsize=(11, 11 / RATIOS[box_type]))
    ax.stackplot(
        history_df["time"],
        history_df["in_use"], history_df["charging"], history_df["on_hold"],
        labels=["In use", "Charging", "On hold"],
    )
    ax.set_ylabel("Number of batteries")
    ax.set_xlabel("Time")
    ax.set_title("Battery fleet composition over time")
    ax.legend(loc="upper left")
    fig.tight_layout()
    if save_path:
        fig.savefig(save_path, dpi=150)
    return fig
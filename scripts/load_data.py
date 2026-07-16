import pandas as pd
from pathlib import Path

import dateparser
import numpy as np

UNLO_locations = ["NLRTM", "NLMSV", "NLBOT", "NLEUR"]

def _add_randomness(df):
    # The dataset cannot be fit on the gamma distribution if arrival times are the same.
    # We add randomness to the arrival time (within +- 30 minutes)

    for location in UNLO_locations:
        df_filtered = df[df["UNLO_bestemming"] == location]

        existing = set(df_filtered["v05_06_Begindt_evenement"])
        new_times = []
        for ts in df_filtered["v05_06_Begindt_evenement"]:
            # Avoid adding a timestamp that already exists in the dataset
            while True:
                candidate = ts + pd.to_timedelta(np.random.uniform(-30, 30), unit="minutes")

                if candidate not in existing:
                    existing.add(candidate)
                    new_times.append(candidate)
                    break

        mask = df["UNLO_bestemming"] == location
        df.loc[mask, "arrival_time_adjusted"] = new_times

    return df


def _parse_datetimes(df):
    df["v05_06_Begindt_evenement"] = df["v05_06_Begindt_evenement"].str.replace(" uur", "")
    # TODO: increase speed
    df["v05_06_Begindt_evenement"] = df["v05_06_Begindt_evenement"].apply(
        lambda x: dateparser.parse(x, languages=["nl"])
    )

    return df

def load_vessel_data():
    folder = Path("./data/IVS_data")

    csv_files = folder.glob("*.csv")

    df = pd.concat(
        [pd.read_csv(file, sep=";") for file in csv_files],
        ignore_index=True
    )


    # Filtering
    df_filtered = df[
        (df["UNLO_bestemming"].isin(UNLO_locations)) &
        (df["v18_Laadvermogen"] >= 5000)
        ].copy()

    # Processing
    df_filtered = _parse_datetimes(df_filtered)
    df_filtered = _add_randomness(df_filtered)

    # Sort chronologically
    df_filtered = df_filtered.sort_values("v05_06_Begindt_evenement")

    return df_filtered
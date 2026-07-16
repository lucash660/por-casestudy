import pandas as pd
from pathlib import Path

UNLO_locations = ["NLRTM", "NLMSV", "NLBOT", "NLEUR"]

def load_vessel_data():
    folder = Path("./data/IVS_data")

    csv_files = folder.glob("*.csv")

    df = pd.concat(
        [pd.read_csv(file, sep=";") for file in csv_files],
        ignore_index=True
    )


    # Filtering and processing
    df_filtered = df[
        (df["UNLO_bestemming"].isin(UNLO_locations)) &
        (df["v18_Laadvermogen"] >= 5000)
        ].copy()

    df_filtered["v05_06_Begindt_evenement"] = df_filtered["v05_06_Begindt_evenement"].str.replace(" uur", "")
    df_filtered["v05_06_Begindt_evenement"] = pd.to_datetime(df_filtered["v05_06_Begindt_evenement"], format="%d %B %Y %H:%M:%S")

    # Sort chronologically
    df_filtered = df_filtered.sort_values("v05_06_Begindt_evenement")


    return df_filtered
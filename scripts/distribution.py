from scipy.stats import gamma
import pandas as pd

def fit_distribution(data):
    data = data.sort_values("arrival_time_adjusted")

    data["interarrival_hours"] = (
            data["arrival_time_adjusted"]
            .diff()
            .dt.total_seconds() / 3600
    )

    df_interarrival = data.dropna(subset=["interarrival_hours"])

    shape, loc, scale = gamma.fit(df_interarrival["interarrival_hours"], floc=0) # the time between vessels cannot have a fixed offset

    return shape, scale
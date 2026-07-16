from scripts.load_data import load_vessel_data, UNLO_locations
from scripts.distribution import fit_distribution
from data.import_prices import load_dayahead_prices
from scripts.plotting_functions import generate_plots

import pandas as pd

import numpy as np

def generate_arrivals(start, shape, scale):

    simulation_days = 90

    simulated = []

    for location in UNLO_locations:
        current_time = start

        while current_time < start + pd.Timedelta(days=simulation_days):

            interarrival = np.random.gamma(shape=shape, scale=scale)
            current_time += pd.Timedelta(hours=interarrival)

            if current_time < start + pd.Timedelta(days=simulation_days):
                simulated.append({
                    "UNLO_bestemming": location,
                    "arrival_time": current_time
                })

    simulated_df = pd.DataFrame(simulated).sort_values("arrival_time")

    return simulated_df

def estimate_soc(start_time, current_time, dayahead_prices):
    # No prices available for this period, return 0% SOC
    if current_time - start_time < pd.Timedelta("15min"):
        return 0

    # Select only prices in this charging period
    prices = [
        (ts, price)
        for ts, price in dayahead_prices
        if start_time <= ts <= current_time
    ]
    

    price_values = [price for _, price in prices]
    if not price_values:
        return 0, prices
    percentile = np.percentile(price_values, 75)
    below_percentile_count = sum(1 for price in price_values if price < percentile)


    # TODO: do not assume 15-min intervals, but calculate based on actual timestamps
    below_percentile_perc = below_percentile_count / len(prices)

    time_charged = (current_time - start_time).total_seconds() / 3600 * below_percentile_perc # in hours
    soc = min(time_charged / 2 * 100, 100)

    return soc

def simulate(arrivals_df, prices_data):

    batteries_rented = 0
    batteries_in_use = 0
    batteries_charging = 0
    batteries_on_hold = 0
    batteries_returned = 0
    soc = 0
    results = []
    prev_t = arrivals_df['arrival_time'].max()

    arrival_times_docked_vessels = []
    start_times_charging_batteries = []
    start_times_batteries_on_hold = []

    charging_times = pd.Series(dtype='timedelta64[ns]')
    for _, row in arrivals_df.iterrows():
        current_time = row['arrival_time']
        location = row['UNLO_bestemming']
        print(f"\nTime: {current_time}, Location: {location}")
        
        for t in arrival_times_docked_vessels.copy():
            # If vessel has left, we charge the empty battery
            if current_time >= t + pd.Timedelta("3h"):
                batteries_in_use -= 1
                arrival_times_docked_vessels.remove(t)

                batteries_charging +=1
                start_times_charging_batteries.append(current_time)

        for t in start_times_charging_batteries.copy():
                                                                            # Avoid calling function when there's no new 15-min interval
            soc, prices_data = estimate_soc(t, current_time, prices_data) if prev_t.ceil("15min") <= t.floor("15min") else soc, prices_data
            
            # If battery is fully charged, make it available to use
            if soc == 100:
                batteries_charging -= 1
                start_times_charging_batteries.remove(t)

                batteries_on_hold += 1
                start_times_batteries_on_hold.append(current_time)

                # TODO: make charging time independent of vessel arrivals
                charging_times.loc[len(charging_times)] = current_time - t
            prev_t = t

        for t in start_times_batteries_on_hold.copy():
            # If a batteries has waited for 2 hours, return it to supplier
            if current_time >= t + pd.Timedelta("2h"):
                batteries_on_hold -= 1
                start_times_batteries_on_hold.remove(t)

                batteries_returned += 1

        # Always serve the vessel with a battery
        arrival_times_docked_vessels.append(current_time)
        batteries_in_use += 1
        # If there's a battery waiting to be used, use it.
        if batteries_on_hold > 0:
            start_times_batteries_on_hold.pop(0)
            batteries_on_hold -= 1

        batteries_rented = batteries_in_use + batteries_charging + batteries_on_hold
        results.append({
            "time": current_time,
            "location": location,
            "in_use": batteries_in_use,
            "charging": batteries_charging,
            "on_hold": batteries_on_hold,
            "rented": batteries_rented,
            "returned_cum": batteries_returned,
            #"reused_cum": batteries_reused,
        })
 
    return {
        "history_df": pd.DataFrame(results),
        "charging_times": charging_times,
        #"hold_outcomes_df": pd.DataFrame(hold_outcomes)
    }

def compute_kpis(results):
    history_df = results["history_df"]
    charging_times = results["charging_times"]
    #hold_outcomes_df = results["hold_outcomes_df"]
 
    kpis = {}

    kpis["peak_fleet_size"] = int(history_df["rented"].max())
    kpis["avg_fleet_size"] = round(history_df["rented"].mean(), 2)
    kpis["peak_in_use"] = int(history_df["in_use"].max())
    kpis["peak_charging"] = int(history_df["charging"].max())
    kpis["peak_on_hold"] = int(history_df["on_hold"].max())

    if len(charging_times) > 0:
        hrs = charging_times.dt.total_seconds() / 3600
        kpis["avg_charging_time_h"] = round(hrs.mean(), 2)
        kpis["p95_charging_time_h"] = round(hrs.quantile(0.95), 2)
        kpis["max_charging_time_h"] = round(hrs.max(), 2)
 
    # Buffer sizing / idle-fee exposure
    # if not hold_outcomes_df.empty:
    #     n_total = len(hold_outcomes_df)
    #     n_returned = (hold_outcomes_df["outcome"] == "returned").sum()
    #     n_reused = (hold_outcomes_df["outcome"] == "reused").sum()
    #     kpis["hold_timeout_rate"] = round(n_returned / n_total, 3)   # -> returned unused
    #     kpis["reuse_rate"] = round(n_reused / n_total, 3)             # -> reused before timeout
    #     if n_reused > 0:
    #         reused_wait_h = (
    #             hold_outcomes_df.loc[hold_outcomes_df["outcome"] == "reused", "wait"]
    #             .dt.total_seconds() / 3600
    #         )
    #         kpis["avg_wait_before_reuse_h"] = round(reused_wait_h.mean(), 2)
 
    return kpis

if __name__ == '__main__':
    data = load_vessel_data()
    prices_data = load_dayahead_prices(data)
    shape, scale = fit_distribution(data)

    start_time = data['arrival_time_adjusted'].min()
    arrivals_df = generate_arrivals(start_time, shape, scale)
    results = simulate(arrivals_df, prices_data)

    kpis = compute_kpis(results)
    generate_plots(results, kpis)

    pass
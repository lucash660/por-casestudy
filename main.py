from scripts.load_data import load_vessel_data, UNLO_locations
from scripts.distribution import fit_distribution
from data.import_prices import load_dayahead_prices
from scripts.plotting_functions import generate_plots

import pandas as pd

import numpy as np

def generate_arrivals(start, shape, scale):
    simulation_days = 89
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

def estimate_soc(start_time, current_time, dayahead_prices, min_charging_time=2):

    prices_forecast = []
    prices = []

    forecast_end = current_time + pd.Timedelta(days=1)

    for ts, price in dayahead_prices:
        if start_time <= ts <= forecast_end:
            prices_forecast.append((ts, price))
            if ts <= current_time:
                prices.append((ts, price))

    if not prices:
        return 0

    price_forecast_values = [price for _, price in prices_forecast]
    price_values = [price for _, price in prices]
  
    charging_threshold = np.percentile(price_forecast_values, 50)
    # We assume battery was charged at times where the prices was below the mean price of the future prices 
    below_threshold = sum(1 for price in price_values if price < charging_threshold)


    # TODO: do not assume 15-min intervals, but calculate based on actual timestamps
    below_threshold_perc = below_threshold / len(prices)

    # TODO: BUFIX, time_charged is same indepent of min charging time
    time_charged = (current_time - start_time).total_seconds() / 3600 * below_threshold_perc # in hours
    soc = min(time_charged / min_charging_time * 100, 100)

    return soc

def simulate(arrivals_df, prices_data):

    batteries_rented = 0
    batteries_in_use = 0
    batteries_charging = 0
    batteries_on_hold = 0
    batteries_returned = 0
    soc = 0
    results = []

    arrival_times_docked_vessels = []
    start_times_charging_batteries = []
    start_times_batteries_on_hold = []

    charging_times = pd.Series(dtype='timedelta64[ns]')
    for _, row in arrivals_df.iterrows():
        current_time = row['arrival_time']
        location = row['UNLO_bestemming']
        print(f"\nTime: {current_time}, Location: {location}")

        for t in start_times_charging_batteries.copy():
                                                                        
            soc = estimate_soc(t, current_time, prices_data)
            #print(f"Battery started charging at {t}, SOC: {soc:.2f}%")
            
            # If battery is fully charged, make it available to use
            if soc == 100:
                batteries_charging -= 1
                start_times_charging_batteries.remove(t)

                batteries_on_hold += 1
                start_times_batteries_on_hold.append((current_time, False))

                # TODO: make charging time independent of vessel arrivals
                charging_times.loc[t] = current_time - t

        for t, using_half_empty_battery in arrival_times_docked_vessels.copy():
            # If vessel has left, we charge the empty battery
            if current_time >= t + pd.Timedelta("3h"):
                batteries_in_use -= 1
                arrival_times_docked_vessels.remove((t, using_half_empty_battery))

                if using_half_empty_battery:
                    # Battery was half empty when vessel started using it, so we need to charge it
                    batteries_charging +=1
                    start_times_charging_batteries.append(current_time)
                else:
                    # Battery was full when vessel started using it, so it can be reused
                    batteries_on_hold += 1
                    start_times_batteries_on_hold.append((current_time, True))

        for t, _ in start_times_batteries_on_hold.copy():
            # If a batteries has waited for 2 hours, return it to supplier
            if current_time >= t + pd.Timedelta("2h"):
                batteries_on_hold -= 1
                start_times_batteries_on_hold.remove((t, _))

                batteries_returned += 1

        # Always serve the vessel with a battery
        batteries_in_use += 1
        # If there's a battery waiting to be used, use it.
        if batteries_on_hold > 0:
            t, using_half_empty_battery = start_times_batteries_on_hold.pop(0)
            batteries_on_hold -= 1

            arrival_times_docked_vessels.append((current_time, using_half_empty_battery))
        else:
            # If there's no battery waiting, we a full one from supplier
            arrival_times_docked_vessels.append((current_time, False))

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


def simulate_A(arrivals_df, prices_data):

    batteries_rented = 0
    batteries_in_use = 0
    batteries_charging = 0
    batteries_on_hold = 0
    batteries_returned = 0
    soc = 0
    results = []
    minimum_charging_time = 1
    charging_time_delta = pd.Timedelta(f"{minimum_charging_time}h")

    arrival_times_docked_vessels = []
    start_times_charging_batteries = []
    start_times_batteries_on_hold = []

    charging_times = pd.Series(dtype='timedelta64[ns]')
    for _, row in arrivals_df.iterrows():
        current_time = row['arrival_time']
        location = row['UNLO_bestemming']
        print(f"\nTime: {current_time}, Location: {location}")

        for t in start_times_charging_batteries[:]:
            if current_time <= t + charging_time_delta: continue # cannot be full
            soc = estimate_soc(t, current_time, prices_data, min_charging_time=minimum_charging_time)
            #print(f"Battery started charging at {t}, SOC: {soc:.2f}%")
            
            # If battery is fully charged, make it available to use
            if soc == 100:
                batteries_charging -= 1
                start_times_charging_batteries.remove(t)

                batteries_on_hold += 1
                start_times_batteries_on_hold.append(current_time)

                # TODO: make charging time independent of vessel arrivals
                charging_times.loc[t] = current_time - t
            assert batteries_charging == len(start_times_charging_batteries)

        for t in arrival_times_docked_vessels[:]:
            # If vessel has left, we charge the empty battery
            if current_time >= t + pd.Timedelta("3h"):
                batteries_in_use -= 1
                arrival_times_docked_vessels.remove(t)

                start_times_charging_batteries.append(current_time)
                batteries_charging += 1

        for t in start_times_batteries_on_hold[:]:
            # If a batteries has waited for 2 hours, return it to supplier
            if current_time >= t + pd.Timedelta("2h"):
                batteries_on_hold -= 1
                start_times_batteries_on_hold.remove(t)

                batteries_returned += 1

        # Always serve the vessel with a battery
        batteries_in_use += 1
        # If there's a battery waiting to be used, use it.
        if batteries_on_hold > 0:
            t = start_times_batteries_on_hold.pop(0)
            batteries_on_hold -= 1

            arrival_times_docked_vessels.append(current_time)
        else:
            # If there's no battery waiting, we a full one from supplier
            arrival_times_docked_vessels.append(current_time)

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

 
    return kpis

if __name__ == '__main__':
    data = load_vessel_data()
    prices_data = load_dayahead_prices(data)
    # shape, scale = fit_distribution(data)

    # start_time = data['arrival_time_adjusted'].min()
    # arrivals_df = generate_arrivals(start_time, shape, scale)
    # results = simulate(arrivals_df, prices_data)
    # results['history_df'].to_csv("./results/results_supplier_B.csv")
    # results['charging_times'].to_csv("./results/charging_times_supplier_B.csv")
    
    # kpis = compute_kpis(results)
    # generate_plots(results, kpis)

    arrivals_df = pd.read_csv("./results/arrivals_df.csv", parse_dates=["arrival_time"])

    results = simulate_A(arrivals_df, prices_data)
    results['history_df'].to_csv("./results/results_supplier_A.csv")
    results['charging_times'].to_csv("./results/charging_times_supplier_A.csv")

    kpis = compute_kpis(results)
    generate_plots(results, kpis)

    pass
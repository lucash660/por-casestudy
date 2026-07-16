import matplotlib.pyplot as plt

def match_distribution(df):
    interarrivals = {}

    for port, group in df.groupby("UNLO_bestemming"):
        times = group["v05_06_Begindt_evenement"].sort_values()
        ia = times.diff().dt.total_seconds() / 3600  # hours
        interarrivals[port] = ia.dropna()


    for port, ia in interarrivals.items():
        plt.figure(figsize=(6, 4))
        plt.hist(ia, bins=40, density=True)
        plt.title(port)
        plt.xlabel("Interarrival time (hours)")
        plt.show()
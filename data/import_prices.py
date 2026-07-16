from dotenv import load_dotenv
load_dotenv()

import os 
import requests
from requests.adapters import HTTPAdapter, Retry
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

ENTSOE_API_KEY = os.getenv("ENTSOE_API_KEY")

def load_dayahead_prices(data):

    period_start = data['arrival_time_adjusted'].min().strftime("%Y%m%d%H%M")
    period_end = data['arrival_time_adjusted'].max().strftime("%Y%m%d%H%M")
    
    url = (
        "https://web-api.tp.entsoe.eu/api"
        f"?documentType=A44"
        f"&out_Domain=10YNL----------L"
        f"&in_Domain=10YNL----------L"
        f"&periodStart={period_start}"
        f"&periodEnd={period_end}"
        f"&contract_MarketAgreement.type=A01"
    )

    
    params = {"securityToken": ENTSOE_API_KEY}
    try:
        session = requests.Session()
        retries = Retry(total=3,
                        backoff_factor=1,
                        status_forcelist=[500,502,503,504],
                        allowed_methods=["GET"])

        adapter = HTTPAdapter(max_retries=retries)
        session.mount("https://", adapter)

        response = session.get(url, params=params, timeout=60)

        response.raise_for_status()
    except requests.RequestException as e:
        print(f"API request failed: {e}")
        return []

    root = ET.fromstring(response.content)
    ns = {"ns": "urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3"}

    results = []
    for period in root.findall(".//ns:Period", ns):
        start_str = period.find("ns:timeInterval/ns:start", ns).text
        resolution_str = period.find("ns:resolution", ns).text  # e.g. "PT15M" or "PT60M"
        
        start = datetime.fromisoformat(start_str.replace("Z", "+00:00"))
        step_minutes = 15 if resolution_str == "PT15M" else 60
        
        for point in period.findall("ns:Point", ns):
            position = int(point.find("ns:position", ns).text)
            price = float(point.find("ns:price.amount", ns).text)
            ts = start + timedelta(minutes=step_minutes * (position - 1))
            results.append((ts.replace(tzinfo=None), price))

    return results

import requests
from bs4 import BeautifulSoup
from config import Config

headers = {'User-Agent': Config.USER_AGENT}

def scrape_url(url):
    resp = requests.get(url, headers=headers, timeout=10)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, 'lxml')
    return soup

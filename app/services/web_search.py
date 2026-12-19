import logging

import requests

from flask import current_app

logger = logging.getLogger(__name__)

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


def search_web(query, max_results=5):
    """
    Retrieve relevant web sources using Tavily.

    Results are evidence candidates only. This function does not determine
    whether a claim is true or credible.
    """
    api_key = current_app.config.get("TAVILY_API_KEY")

    if not api_key:
        logger.warning("Tavily API key is not configured.")
        return []

    payload = {
        "api_key": api_key,
        "query": query,
        "search_depth": "advanced",
        "max_results": max_results,
        "include_answer": False,
        "include_raw_content": False,
    }

    try:
        response = requests.post(
            TAVILY_SEARCH_URL,
            json=payload,
            timeout=20,
        )
        response.raise_for_status()
        data = response.json()

        sources = []
        for result in data.get("results", []):
            sources.append({
                "title": result.get("title", ""),
                "url": result.get("url", ""),
                "content": result.get("content", ""),
                "score": result.get("score", 0),
                "provider": "Tavily",
            })

        return sources

    except requests.RequestException:
        logger.exception("Tavily web search failed.")
        return []

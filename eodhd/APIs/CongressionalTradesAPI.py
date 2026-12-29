# APIs/CongressionalTradesAPI.py

from .BaseAPI import BaseAPI


class CongressionalTradesAPI(BaseAPI):
    """
    Wrapper for the Congressional Trades endpoint:

        GET /api/congressional-trades

    US Congress stock-trade disclosures filed under the STOCK Act, from the
    official Senate EFD and House Clerk sources. Requires the All-in-One plan;
    each request costs 10 API calls.

    Optional filters (flat query keys):
        symbol, chamber (senate/house), bioguide_id,
        transaction_type (purchase/sale/exchange, comma-separated for multiple),
        transaction_date_from, transaction_date_to,
        disclosure_date_from, disclosure_date_to

    Pagination:
        page_offset -> page[offset]   (default 0)
        page_limit  -> page[limit]    (default 20, max 100)
    """

    _CHAMBERS = ("senate", "house")
    _TRANSACTION_TYPES = ("purchase", "sale", "exchange")

    def get_congressional_trades(
        self,
        api_token: str,
        symbol: str = None,
        chamber: str = None,
        bioguide_id: str = None,
        transaction_type: str = None,
        transaction_date_from: str = None,
        transaction_date_to: str = None,
        disclosure_date_from: str = None,
        disclosure_date_to: str = None,
        page_offset: int = None,
        page_limit: int = None,
    ):
        """
        Parameters
        ----------
        api_token : str
            Your EODHD API token.
        symbol : str, optional
            Filter by a single ticker symbol, e.g. "AAPL".
        chamber : str, optional
            Filter by chamber: "senate" or "house".
        bioguide_id : str, optional
            Filter by a member's Bioguide ID, e.g. "S000250".
        transaction_type : str, optional
            One or more of "purchase", "sale", "exchange", comma-separated.
        transaction_date_from, transaction_date_to : str, optional
            Transaction date range, YYYY-MM-DD, inclusive.
        disclosure_date_from, disclosure_date_to : str, optional
            Disclosure date range, YYYY-MM-DD, inclusive.
        page_offset : int, optional
            Pagination offset (records to skip). Default 0.
        page_limit : int, optional
            Records per page. Default 20, maximum 100.

        Returns
        -------
        dict
            JSON response with keys: data (array), meta (total, page), links (next).
        """
        chamber = self._blank_to_none(chamber)
        if chamber is not None:
            chamber = str(chamber).strip().lower()
            if chamber not in self._CHAMBERS:
                raise ValueError("chamber must be 'senate' or 'house'.")

        transaction_type = self._blank_to_none(transaction_type)
        if transaction_type is not None:
            values = [value.strip().lower() for value in str(transaction_type).split(",")]
            if any(value not in self._TRANSACTION_TYPES for value in values):
                raise ValueError(
                    "transaction_type values must be one of 'purchase', 'sale', 'exchange'."
                )
            transaction_type = ",".join(values)

        if bioguide_id is not None:
            bioguide_id = str(bioguide_id).upper()

        querystring = ""
        querystring += self._param("symbol", symbol)
        querystring += self._param("chamber", chamber)
        querystring += self._param("bioguide_id", bioguide_id)
        querystring += self._param("transaction_type", transaction_type)
        querystring += self._param("transaction_date_from", transaction_date_from)
        querystring += self._param("transaction_date_to", transaction_date_to)
        querystring += self._param("disclosure_date_from", disclosure_date_from)
        querystring += self._param("disclosure_date_to", disclosure_date_to)
        querystring += self._pagination(page_offset, page_limit)

        return self._rest_get_method(
            api_key=api_token,
            endpoint="congressional-trades",
            querystring=querystring,
        )

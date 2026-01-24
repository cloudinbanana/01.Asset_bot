
class Strategy:
    def __init__(self, name):
        self.name = name

    def next(self, date, panel, top20_candidates, context):
        """
        date: current date
        panel: daily price panel (all history up to date, or at least sufficient window)
        top20_candidates: list of asset ids
        context: dict containing 'position_id', 'entry_date', 'last_price', 'cash'
        
        Returns:
            action: 'hold', 'buy', 'sell'
            target_id: asset id to buy/sell
            reason: str
            debug_info: dict (optional)
        """
        raise NotImplementedError

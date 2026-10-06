"""Hamis IB-objektumok a tesztekhez: a szerver (és a bot) ugyanazokat a hívásokat kapja, mint az ib_async-tól, de
hálózat és TWS nélkül. Csak azt utánozza, amit a kód ténylegesen használ."""
import datetime as dt
import itertools
from types import SimpleNamespace
from typing import Dict, List, Optional


class Contract:
    def __init__(self, symbol: str, exchange: str = "SMART", currency: str = "USD", secType: str = "STK",
                 lastTradeDateOrContractMonth: str = "", strike: float = 0.0, right: str = "", multiplier: str = ""):
        self.symbol, self.exchange, self.currency, self.secType = symbol, exchange, currency, secType
        self.lastTradeDateOrContractMonth, self.strike, self.right, self.multiplier = (
            lastTradeDateOrContractMonth, strike, right, multiplier)
        self.conId = 0

    def key(self) -> str:
        if self.secType == "OPT":
            return f"{self.symbol}|{self.lastTradeDateOrContractMonth}|{float(self.strike):g}|{self.right}"
        return self.symbol


class Order:
    def __init__(self, action: str, totalQuantity: float, orderType: str, lmtPrice: float = 0.0, auxPrice: float = 0.0,
                 **kw):
        self.action, self.totalQuantity, self.orderType = action, totalQuantity, orderType
        self.lmtPrice, self.auxPrice = lmtPrice, auxPrice
        self.tif, self.orderRef, self.account, self.parentId, self.transmit = "DAY", "", "", 0, True
        self.orderId = self.clientId = self.permId = 0
        self.outsideRth = False
        for k, v in kw.items():
            setattr(self, k, v)


def Stock(symbol, exchange="SMART", currency="USD"):
    return Contract(symbol, exchange, currency)


def Option(symbol, exp, strike, right, exchange="SMART", currency="USD", **kw):
    return Contract(symbol, exchange, currency, "OPT", exp, float(strike), right, "100")


def LimitOrder(action, totalQuantity, lmtPrice, **kw):
    return Order(action, totalQuantity, "LMT", lmtPrice=lmtPrice, **kw)


def StopOrder(action, totalQuantity, stopPrice, **kw):
    return Order(action, totalQuantity, "STP", auxPrice=stopPrice, **kw)


def MarketOrder(action, totalQuantity, **kw):
    return Order(action, totalQuantity, "MKT", **kw)


# a szerver `ibm` paramétere (az ib_async modul helyett)
IBM = SimpleNamespace(Stock=Stock, Option=Option, LimitOrder=LimitOrder, StopOrder=StopOrder, MarketOrder=MarketOrder,
                      Order=Order, Contract=Contract)


class OrderStatus:
    def __init__(self, status: str = "Submitted", qty: float = 0.0):
        self.status, self.filled, self.remaining, self.avgFillPrice = status, 0.0, float(qty), 0.0


class Trade:
    def __init__(self, contract: Contract, order: Order, status: str):
        self.contract, self.order = contract, order
        self.orderStatus = OrderStatus(status, order.totalQuantity)
        self.log: List[SimpleNamespace] = []


class FakeIB:
    """Egy paper számla állapota: tőke, készpénz, pozíciók, árak, megbízások, teljesülések.
    fill_buys: a vételi limit azonnal teljesül-e (alap: nem, mint egy épp beküldött DAY limit);
    fill_sells: a piacképes záró SELL limit azonnal teljesül (alap: igen)."""

    def __init__(self, account: str = "DU1234567", equity: float = 20_000.0, cash: Optional[float] = None,
                 prices: Optional[Dict[str, float]] = None, today: Optional[dt.date] = None, client_id: int = 7311,
                 daily_pnl: float = 0.0, market_open: bool = True, fill_buys: bool = False, fill_sells: bool = True,
                 accounts: Optional[List[str]] = None, reject_loc: bool = False):
        self.account = account
        self.accounts = accounts if accounts is not None else [account]
        self.equity = float(equity)
        self.cash = float(equity if cash is None else cash)
        self.prices: Dict[str, float] = dict(prices or {})
        self.opt_quotes: Dict[str, tuple] = {}
        self.today = today or dt.date.today()
        self.client_id = client_id
        self.daily_pnl = daily_pnl
        self.market_open = market_open
        self.fill_buys, self.fill_sells = fill_buys, fill_sells
        self.reject_loc = reject_loc            # a LOC megbízástípust az IB elutasítja (a bot tartalék útvonalához)
        self.executions_today = False           # True: a reqExecutions csak a mai napot adja (a TWS alapbeállítása)
        self.positions_: Dict[str, dict] = {}
        self._trades: List[Trade] = []
        self._fills: List[SimpleNamespace] = []
        self._ids = itertools.count(100)
        self._perm = itertools.count(9000)
        self.client = SimpleNamespace(getReqId=lambda: next(self._ids))
        self.placed: List[Trade] = []          # minden placeOrder hívás (módosítás is), a tesztek ellenőrzéséhez
        self.cancelled: List[int] = []
        self.connected = True

    # ---- segédfüggvények a tesztekhez
    def add_position(self, sym: str, qty: float, avg_cost: float, price: Optional[float] = None) -> None:
        px = float(price if price is not None else self.prices.get(sym, avg_cost))
        self.prices.setdefault(sym, px)
        self.positions_[sym] = {"contract": Stock(sym), "qty": float(qty), "avg": float(avg_cost), "price": px}
        self.cash -= qty * avg_cost

    def add_option(self, sym: str, exp: str, strike: float, right: str, qty: float, avg_premium: float,
                   bid: float, ask: float) -> str:
        c = Option(sym, exp.replace("-", ""), strike, right)
        k = c.key()
        self.positions_[k] = {"contract": c, "qty": float(qty), "avg": float(avg_premium) * 100.0, "price": (bid + ask) / 2}
        self.opt_quotes[k] = (bid, ask)
        return k

    def add_stop(self, sym: str, qty: float, stop: float, client_id: Optional[int] = None, ref: str = "") -> Trade:
        o = StopOrder("SELL", qty, stop, tif="GTC", orderRef=ref, account=self.account)
        o.orderId, o.clientId, o.permId = next(self._ids), (self.client_id if client_id is None else client_id), next(self._perm)
        t = Trade(Stock(sym), o, "PreSubmitted")
        self._trades.append(t)
        return t

    def open_orders(self) -> List[Trade]:
        return [t for t in self._trades if t.orderStatus.status not in ("Filled", "Cancelled", "ApiCancelled", "Inactive")]

    def nav(self) -> float:
        val = 0.0
        for p in self.positions_.values():
            mult = 100.0 if p["contract"].secType == "OPT" else 1.0
            val += p["qty"] * p["price"] * mult
        return self.cash + val

    # ---- az ib_async felület
    def isConnected(self):
        return self.connected

    def disconnect(self):
        self.connected = False

    def reqMarketDataType(self, t):
        pass

    def sleep(self, s=0.0):
        return True

    def managedAccounts(self):
        return list(self.accounts)

    def accountSummary(self, acc: str = ""):
        nav = self.equity if self.equity else self.nav()
        vals = {"NetLiquidation": nav, "AvailableFunds": self.cash, "BuyingPower": self.cash,
                "TotalCashValue": self.cash, "PreviousDayEquityWithLoanValue": nav - self.daily_pnl}
        return [SimpleNamespace(account=self.account, tag=k, value=str(v), currency="USD") for k, v in vals.items()]

    def accountValues(self, acc: str = ""):
        return []

    def portfolio(self, acc: str = ""):
        out = []
        for p in self.positions_.values():
            c = p["contract"]
            if c.secType == "STK":
                p["price"] = self.prices.get(c.symbol, p["price"])
            out.append(SimpleNamespace(contract=c, position=p["qty"], averageCost=p["avg"], marketPrice=p["price"],
                                       account=self.account))
        return out

    def positions(self, acc: str = ""):
        return [SimpleNamespace(contract=p["contract"], position=p["qty"], avgCost=p["avg"], account=self.account)
                for p in self.positions_.values()]

    def reqAllOpenOrders(self):
        return [t.order for t in self.open_orders()]

    def openTrades(self):
        return self.open_orders()

    def trades(self):
        return list(self._trades)

    def fills(self):
        return list(self._fills)

    def reqPnL(self, account, modelCode=""):
        return SimpleNamespace(dailyPnL=self.daily_pnl)

    def cancelPnL(self, account, modelCode=""):
        pass

    def qualifyContracts(self, *cs):
        out = []
        for c in cs:
            if c.secType == "STK" and c.symbol not in self.prices:
                continue                               # ismeretlen szimbólum
            c.conId = abs(hash(c.key())) % 10 ** 8
            out.append(c)
        return out

    def reqTickers(self, *cs):
        out = []
        for c in cs:
            if c.secType == "OPT":
                bid, ask = self.opt_quotes.get(c.key(), (None, None))
                last = None
            else:
                last = self.prices.get(c.symbol)
                bid, ask = (round(last * 0.9998, 2), round(last * 1.0002, 2)) if last else (None, None)
            out.append(SimpleNamespace(contract=c, bid=bid, ask=ask, last=last, close=last, modelGreeks=None))
        return out

    def reqContractDetails(self, c):
        d = self.today.strftime("%Y%m%d")
        hours = f"{d}:0930-{d}:1600" if self.market_open else f"{d}:CLOSED"
        return [SimpleNamespace(contract=c, liquidHours=hours, tradingHours=hours, marketRuleIds="")]

    def reqMarketRule(self, rid):
        return []

    def _find(self, order: Order) -> Optional[Trade]:
        for t in self._trades:
            if t.order is order or (order.orderId and t.order.orderId == order.orderId
                                    and t.order.clientId == order.clientId):
                return t
        return None

    def _fill(self, t: Trade, price: float) -> None:
        q = float(t.order.totalQuantity)
        t.orderStatus.status, t.orderStatus.filled, t.orderStatus.remaining = "Filled", q, 0.0
        t.orderStatus.avgFillPrice = price
        c = t.contract
        k = c.key()
        sign = 1.0 if t.order.action == "BUY" else -1.0
        mult = 100.0 if c.secType == "OPT" else 1.0
        p = self.positions_.get(k)
        if p is None:
            p = self.positions_[k] = {"contract": c, "qty": 0.0, "avg": price * mult, "price": price}
        new = p["qty"] + sign * q
        if sign > 0 and new > 0:
            p["avg"] = (p["qty"] * p["avg"] + q * price * mult) / new
        p["qty"] = new
        if abs(new) < 1e-9:
            del self.positions_[k]
        self.cash -= sign * q * price * mult
        eid = f"0001f4e8.{len(self._fills) + 1:08d}.01.01"
        com = min(max(1.0, 0.005 * q), 0.01 * q * price) if c.secType == "STK" else 0.65 * q
        self._fills.append(SimpleNamespace(contract=c, execution=SimpleNamespace(
            side="BOT" if sign > 0 else "SLD", shares=q, price=price, orderRef=t.order.orderRef, execId=eid,
            orderId=t.order.orderId, time=dt.datetime.combine(self.today, dt.time(15, 50))),
            commissionReport=SimpleNamespace(execId=eid, commission=com)))
        grp = getattr(t.order, "ocaGroup", "")
        if grp:                                        # OCA-csoport: a többi tag törlődik
            for o in self._trades:
                if o is not t and getattr(o.order, "ocaGroup", "") == grp and o.orderStatus.status not in ("Filled",):
                    o.orderStatus.status = "Cancelled"
        # a teljesült szülő gyereke (védő stop) életbe lép
        for ch in self._trades:
            if ch.order.parentId == t.order.orderId and ch.order.clientId == t.order.clientId:
                ch.orderStatus.status = "PreSubmitted"

    def placeOrder(self, contract: Contract, order: Order) -> Trade:
        t = self._find(order)
        if t is not None:                              # módosítás (pl. a stop átméretezése)
            t.order = order
            t.orderStatus.remaining = float(order.totalQuantity)
            self.placed.append(t)
            return t
        if not order.orderId:
            order.orderId = next(self._ids)
        order.clientId = self.client_id
        order.permId = next(self._perm)
        status = "PreSubmitted" if order.orderType == "STP" else "Submitted"
        if order.orderType == "LOC" and self.reject_loc:
            status = "Inactive"
        t = Trade(contract, order, status)
        if status == "Inactive":
            t.log.append(SimpleNamespace(message="Order type LOC is not supported (teszt)"))
            for ch in self._trades:                    # a bracket-gyerek a szülővel együtt elbukik
                if ch.order.parentId == order.orderId and ch.order.clientId == order.clientId:
                    ch.orderStatus.status = "Cancelled"
        self._trades.append(t)
        self.placed.append(t)
        if order.orderType in ("LMT", "MKT"):
            px = order.lmtPrice or self.prices.get(contract.symbol)
            if order.action == "SELL" and self.fill_sells:
                if contract.secType == "OPT":
                    px = self.opt_quotes.get(contract.key(), (px, px))[0] or px
                self._fill(t, float(px))
            elif order.action == "BUY" and self.fill_buys:
                self._fill(t, float(px))
        return t

    def auction(self, prices: Optional[Dict[str, float]] = None) -> None:
        """Záró aukció: a LOC megbízások a záróáron teljesülnek, ha a limit engedi."""
        for t in list(self._trades):
            if t.order.orderType != "LOC" or t.orderStatus.status in ("Filled", "Cancelled", "Inactive"):
                continue
            px = float((prices or {}).get(t.contract.symbol, self.prices.get(t.contract.symbol)))
            ok = px <= t.order.lmtPrice if t.order.action == "BUY" else px >= t.order.lmtPrice
            if ok:
                self._fill(t, px)
            else:
                t.orderStatus.status = "Cancelled"
                for ch in self._trades:
                    if ch.order.parentId == t.order.orderId and ch.order.clientId == t.order.clientId:
                        ch.orderStatus.status = "Cancelled"

    def reqExecutions(self, flt=None):
        """Mint az ib_async: a reqExecutions új Fill-objektumokat ad üres díjjelentéssel (a valódi díj az ib.fills()
        korábbi objektumain van). executions_today: csak a mai végrehajtások (a TWS alapbeállítása)."""
        out = []
        for f in self._fills:
            if self.executions_today and f.execution.time.date() != self.today:
                continue
            out.append(SimpleNamespace(contract=f.contract, execution=f.execution,
                                       commissionReport=SimpleNamespace(execId="", commission=0.0)))
        return out

    def cancelOrder(self, order: Order):
        t = self._find(order)
        if t is not None and t.orderStatus.status not in ("Filled",):
            t.orderStatus.status = "Cancelled"
            self.cancelled.append(order.orderId)
            for ch in self._trades:                    # a bracket-gyerek a szülővel együtt törlődik
                if ch.order.parentId and ch.order.parentId == order.orderId and ch.orderStatus.status != "Filled":
                    ch.orderStatus.status = "Cancelled"
        return t

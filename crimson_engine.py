"""CrimsonRoute BI: object-oriented distribution profitability engine.
All records are synthetic; money in JOD, distance in km, fuel in litres.
"""
# SECTION 1 — Setup and validation (Parts 1–3)
from abc import ABC, abstractmethod
from datetime import date
from math import isfinite
import csv
import json
import io

BRANCHES = ("Amman", "Zarqa", "Irbid", "Aqaba")
SERVICES = frozenset({"Standard", "Express"})
LOW_MARGIN, LOW_COMPLETION = 10, 90
LOSS, MARGIN_RISK, COMPLETION_RISK = 1, 2, 4  # bitwise risk mask

def number(value, label, minimum=0, integer=False):
    """Cast text to a numeric type and validate the domain."""
    try:
        x = float(value)
    except (ValueError, TypeError):
        raise ValueError(f"{label} must be numeric")
    if not isfinite(x) or x < minimum:
        raise ValueError(f"{label} must be at least {minimum}")
    if integer and x != int(x):
        raise ValueError(f"{label} must be a whole number")
    return int(x) if integer else x

# SECTION 2 — Abstract route, encapsulation, properties and calculations
class Route(ABC):
    created_count = 0

    def __init__(self, route_id, day, branch, name, planned, delivered,
                 km, hours, efficiency, fuel_price, price, wage, fixed):
        self.route_id = str(route_id).strip().upper()
        self.day = date.fromisoformat(str(day)).isoformat()
        self.branch = str(branch)
        self.name = str(name).strip()
        if not self.route_id or not self.name or self.branch not in BRANCHES:
            raise ValueError("Valid ID, name and branch are required")
        self.__planned = number(planned, "Planned", 1, True)
        self.delivered = delivered
        self.km = number(km, "Distance", 0.01)
        self.hours = number(hours, "Hours", 0.01)
        self.efficiency = number(efficiency, "km/L", 0.01)
        self.fuel_price = number(fuel_price, "Fuel price")
        self.price = number(price, "Revenue/delivery")
        self.wage = number(wage, "Wage/hour")
        self.fixed = number(fixed, "Fixed cost")
        Route.created_count += 1

    @property
    def planned(self):
        return self.__planned

    @property
    def delivered(self):
        return self.__delivered

    @delivered.setter
    def delivered(self, value):
        x = number(value, "Delivered", 0, True)
        if x > self.planned:
            raise ValueError("Delivered cannot exceed planned")
        self.__delivered = x

    @property
    @abstractmethod
    def service(self):
        pass

    @abstractmethod
    def handling_rate(self):
        pass

    def metrics(self, fuel_change=0, revenue_change=0):
        f = number(100 + float(fuel_change), "Fuel index") / 100
        p = number(100 + float(revenue_change), "Revenue index") / 100
        fuel = self.km / self.efficiency * self.fuel_price * f
        labor = self.hours * self.wage
        handling = self.delivered * self.handling_rate()
        revenue = self.delivered * self.price * p
        cost = fuel + labor + handling + self.fixed
        profit = revenue - cost
        margin = 100 * profit / revenue if revenue else None
        completion = 100 * self.delivered / self.planned
        mask = 0
        if profit < 0:
            mask |= LOSS
        if margin is None or margin < LOW_MARGIN:
            mask |= MARGIN_RISK
        if completion < LOW_COMPLETION:
            mask |= COMPLETION_RISK
        if mask & LOSS:
            status = "Loss"
        elif mask & (MARGIN_RISK | COMPLETION_RISK):
            status = "Watch"
        else:
            status = "Healthy"
        return dict(revenue=revenue, fuel=fuel, labor=labor,
                    handling=handling, fixed=self.fixed, cost=cost,
                    profit=profit, margin=margin, completion=completion,
                    mask=mask, status=status)

    def as_dict(self):
        return dict(route_id=self.route_id, day=self.day, branch=self.branch,
                    name=self.name, service=self.service, planned=self.planned,
                    delivered=self.delivered, km=self.km, hours=self.hours,
                    efficiency=self.efficiency, fuel_price=self.fuel_price,
                    price=self.price, wage=self.wage, fixed=self.fixed)

    def __str__(self):
        return f"{self.route_id}: {self.name} ({self.service})"

    @classmethod
    def from_dict(cls, record):
        fields = record.copy()
        service = fields.pop("service")
        if service not in SERVICES:
            raise ValueError("Unknown service")
        subtype = StandardRoute if service == "Standard" else ExpressRoute
        return subtype(**fields)

# SECTION 3 — Inheritance and polymorphism
class StandardRoute(Route):
    @property
    def service(self):
        return "Standard"

    def handling_rate(self):
        return 0.15

class ExpressRoute(Route):
    @property
    def service(self):
        return "Express"

    def handling_rate(self):
        return 0.65

# SECTION 4 — Composition, collections, CRUD and search
class RoutePortfolio:
    def __init__(self, records=()):
        self.__routes = []
        self.audit = []
        for item in records:
            self.add(Route.from_dict(item), log=False)

    def __len__(self):
        return len(self.__routes)

    def __iter__(self):
        return iter(self.__routes)

    def find(self, route_id):
        for route in self.__routes:
            if route.route_id == str(route_id).upper().strip():
                return route
        return None

    def add(self, route, log=True):
        if not isinstance(route, Route):
            raise TypeError("Expected a Route object")
        if self.find(route.route_id) is not None:
            raise ValueError("Duplicate route ID")
        self.__routes.append(route)
        if log:
            self.audit.append(("ADD", route.route_id))

    def update(self, route_id, changes):
        old = self.find(route_id)
        if old is None:
            raise KeyError("Route not found")
        data = old.as_dict()
        data.update(changes)
        data["route_id"] = old.route_id
        replacement = Route.from_dict(data)  # validate before replacing
        index = self.__routes.index(old)
        self.__routes[index] = replacement
        self.audit.append(("UPDATE", old.route_id))

    def delete(self, route_id):
        old = self.find(route_id)
        if old is None:
            raise KeyError("Route not found")
        self.__routes.remove(old)
        self.audit.append(("DELETE", old.route_id))

    def filter(self, branch="All", service="All", query=""):
        result = []
        for route in self.__routes:
            if branch != "All" and route.branch != branch:
                continue
            if service != "All" and route.service != service:
                continue
            text = f"{route.route_id} {route.name} {route.branch}".lower()
            if query.lower().strip() not in text:
                continue
            result.append(route)
        return result

    def export_csv(self):
        output = io.StringIO()
        fields = list(next(iter(self.__routes)).as_dict()) if self.__routes else [
            "route_id","day","branch","name","service","planned","delivered",
            "km","hours","efficiency","fuel_price","price","wage","fixed"]
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for route in self.__routes:
            writer.writerow(route.as_dict())
        return output.getvalue()

# SECTION 5 — Business intelligence and scenario analysis
class DecisionEngine:
    @staticmethod
    def report(routes, fuel_change=0, revenue_change=0):
        rows = []
        totals = {key: 0.0 for key in
                  ("revenue", "fuel", "labor", "handling", "fixed", "cost", "profit")}
        planned = delivered = 0
        for route in routes:
            result = route.metrics(fuel_change, revenue_change)
            rows.append({**route.as_dict(), **result})
            for key in totals:  # nested for loop over cost categories
                totals[key] += result[key]
            planned += route.planned
            delivered += route.delivered
        totals["planned"] = planned
        totals["delivered"] = delivered
        totals["completion"] = 100 * delivered / planned if planned else None
        totals["margin"] = 100 * totals["profit"] / totals["revenue"] if totals["revenue"] else None
        totals["loss_routes"] = sum(row["status"] == "Loss" for row in rows)
        totals["watch_routes"] = sum(row["status"] == "Watch" for row in rows)
        ranked = sorted(rows, key=lambda row: row["profit"], reverse=True)
        branches = {}
        for branch in BRANCHES:
            branches[branch] = sum(row["profit"] for row in rows if row["branch"] == branch)
        return {"totals": totals, "rows": ranked, "branches": branches}

    @staticmethod
    def recommendation(row):
        if row["mask"] & LOSS:
            return "Review price, distance and fixed cost"
        elif row["mask"] & COMPLETION_RISK:
            return "Review failed deliveries and scheduling"
        elif row["mask"] & MARGIN_RISK:
            return "Review handling cost and contribution margin"
        else:
            return "Maintain service; monitor unit economics"

    @staticmethod
    def break_even(route):
        """Minimum completed drops at fixed km and hours; None if impossible."""
        unit_contribution = route.price - route.handling_rate()
        if unit_contribution <= 0:
            return None
        m = route.metrics()
        required = 0
        fixed_cost = m["fuel"] + m["labor"] + route.fixed
        # Bounded while loop: test every feasible delivery count.
        while required <= route.planned:
            if required * unit_contribution >= fixed_cost - 1e-9:
                break
            required += 1
        return required if required <= route.planned else None

# SECTION 6 — Synthetic data, identical in the website
def sample_records():
    columns = ("route_id","day","branch","name","service","planned","delivered",
               "km","hours","efficiency","fuel_price","price","wage","fixed")
    raw = [
        ("CR-101","2026-12-21","Amman","West Amman","Standard",48,46,54,5.0,12,0.91,3.8,4.5,9),
        ("CR-102","2026-12-21","Amman","Airport corridor","Express",34,30,105,6,10,0.91,5.5,5,13),
        ("CR-103","2026-12-22","Zarqa","Industrial belt","Standard",55,52,80,6,11,0.91,3.5,4.5,12),
        ("CR-104","2026-12-22","Irbid","University district","Standard",40,37,65,5.5,12,0.91,3.9,4.5,10),
        ("CR-105","2026-12-23","Aqaba","South express","Express",22,13,210,8.5,8,0.91,4.5,5.7,20),
        ("CR-106","2026-12-24","Amman","Downtown","Standard",60,56,37,6.5,11,0.91,3.1,4.5,8),
        ("CR-107","2026-12-24","Zarqa","Outer suburbs","Express",29,21,154,7,9,0.91,4.2,5,18),
        ("CR-108","2026-12-25","Irbid","Northern express","Express",43,42,120,6.2,11,0.91,5.8,5,15),
        ("CR-109","2026-12-26","Aqaba","Coastal city","Standard",33,31,49,4.5,12,0.91,3.6,4.5,9),
        ("CR-110","2026-12-27","Amman","Eastern hub","Standard",45,43,72,5.2,12,0.91,3.6,4.5,11),
    ]
    return [dict(zip(columns, row)) for row in raw]

# SECTION 7 — Extra course list operations and console menu
def course_demo(portfolio):
    ids = [route.route_id for route in portfolio]
    queue = ids.copy()
    queue.insert(0, "PRIORITY")
    next_task = queue.pop(0)
    queue.extend(["QA", "REPORT"])
    queue.remove("QA")
    last_routes = queue[-3:]
    queue.sort()
    queue.reverse()
    unique_branches = set(route.branch for route in portfolio)
    order = tuple(queue)
    schedule = list(range(1, 4))
    merged = ["PLAN"] + schedule
    flags = (LOSS | MARGIN_RISK) & LOSS
    return dict(next_task=next_task, remaining=queue, last_routes=last_routes,
                branches=sorted(unique_branches), immutable_order=order,
                steps=merged, flag=flags, has_report="REPORT" in queue)

def course_coverage_lab(portfolio):
    """Run every remaining PBI technique on an isolated training example."""
    # Part 1: construct every data type listed on slide 23.
    manifest = portfolio.export_csv().encode("utf-8")
    editable_manifest = bytearray(manifest)
    manifest_header = memoryview(editable_manifest)
    route_count = int(len(portfolio))
    fuel_price = float("0.91")
    coordinate = complex(3, 4)  # illustrative Cartesian hub offset
    branch_names = set(route.branch for route in portfolio)
    data_examples = {
        "str": str("CRIMSON"), "int": route_count,
        "float": fuel_price, "complex": coordinate,
        "list": list(branch_names), "tuple": tuple(BRANCHES),
        "range": range(1, 5), "dict": {"routes": route_count},
        "set": branch_names, "frozenset": frozenset(SERVICES),
        "bool": bool(route_count), "bytes": manifest,
        "bytearray": editable_manifest, "memoryview": manifest_header,
        "NoneType": None,
    }
    types = {key: type(value).__name__
             for key, value in data_examples.items()}
    # Part 2: arithmetic, comparison, Boolean and bit masks.
    a, b = 15, 4
    arithmetic = (a+b, a-b, a*b, a/b, a%b, a//b, a**2)
    comparisons = (a == b, a != b, a > b, a < b, a >= b, a <= b)
    logical = (a > b and b > 0, a < b or b > 0, not a == b)
    flags = (LOSS | MARGIN_RISK, (LOSS | MARGIN_RISK) & LOSS)
    # Part 3: adapted course exercises; illustrative training assumptions.
    contribution = 10*5 + 5*8
    handling_cost = 15*10
    spend = 150.0
    if spend < 50:
        discount = 0
    elif spend < 100:
        discount = .05
    elif spend < 200:
        discount = .10
    else:
        discount = .15
    final_invoice = spend * (1-discount)
    scores = [95, 86, 92]  # sample route service scores in percent
    performance = []
    for score in scores:
        if score >= 90:
            performance.append("Pass")
        else:
            performance.append("Review")
    average_score = sum(scores) / len(scores)
    delta = 0
    if delta > 0:
        direction = "Increase"
    elif delta < 0:
        direction = "Decrease"
    else:
        direction = "Unchanged"
    day = "Friday"  # assumed training schedule: Fri/Sat off
    if day in ("Friday", "Saturday"):
        calendar = "Weekend"
    elif day in ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday"):
        calendar = "Workday"
    else:
        calendar = "Invalid day"
    # Part 4: list operations, including repetition and stepped slicing.
    queue = ["CR-101", "CR-102", "CR-103", "CR-104"]
    first, third = queue[0], queue[2]
    stepped, reverse = queue[::2], queue[::-1]
    copied = queue[:]
    copied[1:3] = ["QA", "QA"]
    copied.append("REPORT")
    copied.extend(["EXPORT", "ARCHIVE"])
    copied.remove("QA")
    popped = copied.pop(1)
    joined = copied + ["DONE"] * 2
    ordered = sorted([10, "2", 1], key=str)
    # Part 5: dictionary manipulation, for/while, skip and stop.
    record = {"route": first, "priority": "Normal", "temp": True}
    record["priority"] = "High"
    record["status"] = "Ready"
    del record["temp"]
    dictionary_keys = [key for key in record]
    slots = []
    for slot in range(1, 15, 3):
        if slot == 4:
            continue
        if slot == 13:
            break
        slots.append(slot)
    parity = []
    index = 1
    while index <= 5:
        parity.append("Even" if index % 2 == 0 else "Odd")
        index += 1
    matrix = []
    for route in range(1, 3):
        for crates in range(1, 4):
            matrix.append(route * crates)
    label_chars = [letter for letter in "CR"]
    return {
        "types": types, "manifest_ok": bytes(manifest_header) == manifest,
        "manifest_header": manifest.splitlines()[0].decode("utf-8"),
        "hub_offset": abs(coordinate), "casts": (int(2.8), float(2)),
        "arithmetic": arithmetic, "comparisons": comparisons,
        "logical": logical, "flags": flags, "contribution": contribution,
        "handling_cost": handling_cost, "discount": discount,
        "final_invoice": final_invoice, "performance": performance,
        "average_score": average_score, "direction": direction,
        "calendar": calendar, "first_third": (first, third),
        "stepped": stepped, "reverse": reverse, "popped": popped,
        "joined": joined, "membership": "REPORT" in joined,
        "ordered": ordered, "dictionary": record,
        "dictionary_keys": dictionary_keys, "removed": "temp" not in record,
        "slots": slots, "parity": parity, "matrix": matrix,
        "label_chars": label_chars,
    }


def console_menu():
    portfolio = RoutePortfolio(sample_records())
    while True:
        print("\n1. KPI report   2. Search route   3. Scenario   0. Exit")
        choice = input("Select option: ").strip()
        try:
            if choice == "0":
                break
            elif choice == "1":
                r = DecisionEngine.report(portfolio)
                print(f"Contribution: JOD {r['totals']['profit']:.2f}")
            elif choice == "2":
                route = portfolio.find(input("Route ID: "))
                print(route if route else "Not found")
            elif choice == "3":
                fuel = float(input("Fuel change (%): "))
                r = DecisionEngine.report(portfolio, fuel)
                print(f"Scenario contribution: JOD {r['totals']['profit']:.2f}")
            else:
                print("Invalid choice")
                continue
        except (ValueError, KeyError) as error:
            print("Error:", error)

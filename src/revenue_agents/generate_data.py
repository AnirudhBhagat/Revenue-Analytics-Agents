# from __future__ import __annotations__

import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from faker import Faker

fake = Faker()

@dataclass(frozen=True)
class GenConfig:
    seed: int = 42
    n_customers: int = 5000
    start_date: date = date(2024,1,1)
    end_date: date = date(2024,12,1)

    # segment mix
    segment_probs = {"SMB": 0.70, "Mid": 0.25, "Ent": 0.05}
    channel_probs = {"SelfServe": 0.65, "Sales": 0.30, "Partner": 0.05}
    region_probs = {"NA": 0.55, "EMEA": 0.25, "APAC": 0.20}

    # plan prices (monthly)
    plan_price = {"Basic": 49, "Pro": 99, "Biz": 249}

    # churn monthly probabilities by segment (roughly realistic)
    churn_prob = {"SMB": 0.035, "Mid": 0.020, "Ent": 0.010}

    # upgrade downgrade monthly probabilities when active
    upgrade_prob = {"SMB": 0.015, "Mid": 0.020, "Ent": 0.030}
    downgrade_prob = {"SMB": 0.010, "Mid": 0.010, "Ent": 0.008}

    # reactivation probability for churned customers
    reactivate_prob = {"SMB": 0.010, "Mid": 0.008, "Ent": 0.006}


def _choice_from_probs(probs: dict[str, float]) -> str:
    keys = list(probs.keys())
    p = np.array(list(probs.values()), dtype = float)
    p = p / p.sum()
    return str(np.random.choice(keys, p=p))


def _month_starts(start: date, end: date) -> list[date]:
    # returns first day of each month between start and end (inclusive)
    cur = date(start.year, start.month, 1)
    out = []
    while cur <= end:
        out.append(cur)
        # advance one month
        if cur.month == 12:
            cur = date(cur.year + 1,1,1)
        else:
            cur = date(cur.year, cur.month +1, 1)
    return out


def generate_dataset(cfg: GenConfig, out_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    np.random.seed(cfg.seed)
    random.seed(cfg.seed)
    Faker.seed(cfg.seed)

    out_dir.mkdir(parents = True, exist_ok = True)

    # Customer
    customers = []
    for i in range(cfg.n_customers):
        segment = _choice_from_probs(cfg.segment_probs)
        channel = _choice_from_probs(cfg.channel_probs)
        region = _choice_from_probs(cfg.region_probs)
        signup_dt = fake.date_between_dates(cfg.start_date, cfg.end_date)
        customers.append(
            {
                "customer_id": f"C{i:07d}",
                "signup_date": pd.to_datetime(signup_dt),
                "segment": segment,
                "channel": channel,
                "region": region,
            }
        )
    
    customers_df = pd.DataFrame(customers)

    # Events
    month_starts = _month_starts(cfg.start_date, cfg.end_date)
    events = []

    # initial plan assigment at signup -> first event "new"
    for row in customers_df.itertuples(index = False):
        # start plan distribution influenced by segment
        if row.segment == "Ent":
            plan = np.random.choice(["Pro", "Biz"], p = [0.35, 0.65])
        elif row.segment == "Mid":
            plan = np.random.choice(["Basic", "Pro", "Biz"], p = [0.20, 0.65, 0.15])
        else:
            plan = np.random.choice(["Basic", "Pro"], p = [0.75, 0.25])
        
        price = cfg.plan_price[str(plan)]
        events.append(
            {
                "customer_id": row.customer_id,
                "event_date": row.signup_date,
                "event_type": "new",
                "plan": plan,
                "mrr_delta": float(price),
                "segment": row.segment,
                "channel": row.channel,
                "region": row.region,
            }

        )

    # state tracking
    state = {r.customer_id: {"active": True, "plan": None} for r in customers_df.itertuples(index = False)}
    for e in events:
        state[e["customer_id"]]["plan"] = e["plan"]
    
    # simulate monthly lifecycle after signup
    for m in month_starts:
        for row in customers_df.itertuples(index = False):
            cid = row.customer_id
            # skip month before signup month
            if m < row.signup_date.date().replace(day = 1):
                continue

            seg = row.segment
            active = state[cid]["active"]
            plan = state[cid]["plan"]

            if active:
                # churn?
                if np.random.random() < cfg.churn_prob[seg]:
                    price = cfg.plan_price[str(plan)]
                    events.append(
                        {
                            "customer_id": cid,
                            "event_date": pd.to_datetime(m),
                            "event_type": "cancel",
                            "plan": plan,
                            "mrr_delta": - float(price),
                            "segment": seg,
                            "channel": row.channel,
                            "region": row.region,    
                        }
                    )
                    state[cid]["active"] = False
                    continue

                # upgrade/downgrade?
                r = np.random.random()
                if r < cfg.upgrade_prob[seg]:
                    # upgrade one step if possible
                    new_plan = {"Basic": "Pro", "Pro": "Biz", "Biz":"Biz"}[str(plan)]
                    if new_plan != plan:
                        delta = cfg.plan_price[new_plan] - cfg.plan_price[str(plan)]
                        events.append(
                            {
                                "customer_id": cid,
                                "event_date": pd.to_datetime(m),
                                "event_type": "upgrade",
                                "plan": new_plan,
                                "mrr_delta": float(delta),
                                "segment": seg,
                                "channel": row.channel,
                                "region": row.region,
                            }
                        )
                        state[cid]["plan"] = new_plan
                    continue
                
                
                if r < cfg.upgrade_prob[seg] + cfg.downgrade_prob[seg]:
                    # downgrade one step if possible
                    new_plan = {"Biz": "Pro", "Pro": "Basic", "Basic":"Basic"}[str(plan)]
                    if new_plan != plan:
                        delta = cfg.plan_price[new_plan] - cfg.plan_price[str(plan)]
                        events.append(
                            {
                                "customer_id":cid,
                                "event_date": pd.to_datetime(m),
                                "event_type": "downgrade",
                                "plan": new_plan,
                                "mrr_delta": float(delta),
                                "segment": seg,
                                "channel": row.channel,
                                "region": row.region,
                            }
                        )
                        state[cid]["plan"] = new_plan
                    continue

                else:
                    # reactivation?
                    if np.random.random() < cfg.reactivate_prob[seg]:
                        # reactivate at Basic/Pro/Biz depending on segment
                        if seg == "Ent":
                            new_plan = np.random.choice(["Pro", "Biz"], p = [0.4, 0.6])
                        elif seg == "Mid":
                            new_plan = np.random.choice(["Basic", "Pro", "Biz"], p = [0.25, 0.60, 0.15])
                        else:
                            new_plan = np.random.choice(["Basic", "Pro"], p = [0.80, 0.20])
                        

                        price = cfg.plan_price[str(new_plan)]
                        events.append(
                            {
                                "customer_id": cid,
                                "event_date": pd.to_datetime(m),
                                "event_type": "reactivation",
                                "plan": new_plan,
                                "mrr_delta": float(price),
                                "segment": seg,
                                "channel": row.channel,
                                "region": row.region,

                            }
                        )
                        state[cid]["activate"] = True
                        state[cid]["plan"] = new_plan
    
    events_df = pd.DataFrame(events).sort_values(["event_date", "customer_id"]).reset_index(drop = True)

    # write
    customers_df.to_csv(out_dir / "customers.csv", index = False)
    events_df.to_csv(out_dir / "subscription_events.csv", index = False)
    return customers_df, events_df

if __name__ == "__main__":
    cfg = GenConfig()
    generate_dataset(cfg, Path("data"))
    print("Wrote: data/customers.csv and data/subscription_events.csv")




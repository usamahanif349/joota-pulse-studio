"""Curated, source-attributed research snapshot; not live brand account analytics."""
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from core import current_user

router=APIRouter(prefix="/api/intelligence")
User=Annotated[str,Depends(current_user)]
SOURCES={
    "sentiment":"https://github.com/usamahanif349/pk-footwear-sentiment-analysis",
    "budget":"https://github.com/usamahanif349/pk-footwear-budget-optimizer",
    "audience":"https://github.com/usamahanif349/pk-footwear-audience-engine",
    "live_audience":"https://joota-pulse.vercel.app"
}
PLATFORMS=["Facebook","Instagram","TikTok","Google","YouTube"]
BRANDS={
    "Borjan":{"positive":49,"negative":31,"reviews":147,"shares":[31.5,28.6,23.6,16.0,.4],
              "angle":"Show the actual design and fit. Address price and quality questions with verified details.",
              "caption":"Discover the design",
              "evidence":"Project 2 reports 73% positive comfort mentions and 72% positive design mentions from Project 1. These are topic-level signals, not product specifications."},
    "Servis":{"positive":31,"negative":17,"reviews":576,"shares":[35.6,20.3,25.4,16.4,2.3],
              "angle":"Show the product design and test a nostalgia-themed creative where appropriate.",
              "caption":"A closer look at the design",
              "evidence":"Project 2 reports 74% positive design mentions. Project 3 reports nostalgia and meme buzz in 32% of Servis comments. Project 1 has YouTube comments only for Servis."},
    "Ndure":{"positive":33,"negative":38,"reviews":158,"shares":[22.2,22.9,40.1,12.8,1.9],
             "angle":"Address sizing and store-service concerns with verified size guidance and contact information.",
             "caption":"Find your fit",
             "evidence":"Project 2 reports 77% negative sizing mentions and 71% negative in-store service mentions. These are historical aspect signals, not current service ratings."}
}
COVERED=["Borjan","Servis","Ndure","Stylo","Metro","Hush Puppies","Insignia","ECS","Starlet","Walkeaze","Unze London"]
AUDIENCE={"snapshot":"Original Project 3 snapshot, 12 Nov 2026","comments":6724,"videos":690,"brands":8,
          "buying_questions_on_brand_videos":65,"answered":1,"buying_questions_on_creator_videos":832,
          "action":"Test clear price, purchase and delivery information in videos; answer buying questions promptly. Confirm all details before publication.",
          "limitations":"Historical YouTube-only research; audience labels and correlations are imperfect. These totals are not brand-specific."}

def allocation(shares,budget):
    # Normalize source percentages (rounded in the source) and allocate whole PKR.
    weights=[round(x*10) for x in shares]
    total=sum(weights)
    amounts=[budget*w//total for w in weights]
    remaining=budget-sum(amounts)
    ranking=sorted(range(len(weights)),key=lambda i:(budget*weights[i]%total,-i),reverse=True)
    for i in ranking[:remaining]:
        amounts[i]+=1
    return [{"platform":name,"source_share_pct":share,"amount_pkr":amount}
            for name,share,amount in zip(PLATFORMS,shares,amounts)]

@router.get("/brief")
def brief(user:User,brand:str=Query(max_length=100),budget:int=Query(default=1000000,ge=0,le=100000000)):
    if brand not in COVERED:
        raise HTTPException(404,"Brand is not covered by our research")
    row=BRANDS.get(brand)
    return {"brand":brand,"sources":SOURCES,"audience":AUDIENCE,"snapshot":True,
            "sentiment":({"positive_pct":row["positive"],"negative_pct":row["negative"],"reviews":row["reviews"],
                           "method":"Historical Project 1 XLM-R predictions reported in Project 2. Accuracy on labeled reviews: 0.55; not verified brand-wide sentiment."} if row else None),
            "budget":({"amount_pkr":budget,"allocation":allocation(row["shares"],budget),
                        "method":"Illustrative fixed-share scaling of the Project 2 simulated PKR 1M plan; not a new optimization or real advertising forecast."} if row else None),
            "creative":({"angle":row["angle"],"caption":row["caption"],"evidence":row["evidence"]} if row else None)}

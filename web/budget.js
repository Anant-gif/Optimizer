"use strict";

// Python orders the options by exact objective, then by spend for ties.
// Walking from best to worst, only a strictly lower budget can add a choice.
function budgetSteps(options,dayLimit){
  const steps=[];
  for(const r of options){
    if(!r.candidate||(dayLimit!=null&&r.days>dayLimit))continue;
    if(r.rank==null||r.minimum_budget==null)return [];
    const previous=steps[steps.length-1];
    if(!previous||Number(r.minimum_budget)<Number(previous.minimum_budget))steps.push(r);
  }
  return steps.reverse();
}

// Both calculations share the same price book, quantity and purchasing rules.
// Each invocation owns its process. Clone candidate BOMs and always restore them.
module.exports = function run({cases, compare, defaults, items, yuan}, input) {
  const {id, count, prices, rules, wire, edits} = input;
  if (cases.length !== 18) throw Error('CANDIDATES');
  const args = {...defaults(), count: String(count), prices, rules, wire};
  if (!prices || typeof prices !== 'object' || Array.isArray(prices) ||
      !rules || typeof rules !== 'object' || Array.isArray(rules)) throw Error('PRICE_BOOK');
  for (const pair of Object.values(prices)) {
    if (!Array.isArray(pair) || pair.length !== 2 || pair.some(v=>typeof v !== 'string'))
      throw Error('PRICE_PAIR');
  }
  const baseline = compare(id, args);
  const unpack = s => ({
    tier:s.t, width:s.c.board.width, height:s.c.board.height, excluded:s.removed,
    block:s.block, missing:s.quote.missing, items:items(s.c.board.parts),
    knownCNY:yuan(s.quote.known), totalCNY:s.cost === null ? null : yuan(s.cost), note:s.note
  });
  const rows = baseline.rows.map(unpack);
  if (!edits) return {rows, comparison:baseline.scope};
  const allowed = id === 'RC' ? ['R1','C1'] : id === 'LED' ? ['R1'] : [];
  if (!Array.isArray(edits) || !allowed.length ||
      new Set(edits.map(e=>e.ref)).size !== edits.length) throw Error('EDIT_SCOPE');
  const saved = baseline.rows.map(({c})=>[c.board,c.board.parts]);
  const summarize = s => s.quote.rows.map(x=>({
    refs:x.refs, supplier:x.supplier, mpn:x.mpn, required:x.quantity,
    buy:x.buy, channel:x.source, amountCNY:x.cost === null ? null : yuan(x.cost)
  }));
  // Channel A vs B uses the exact same post-edit BOM, never two board variants.
  function sameBoard(s) {
    const total = channel => {
      const values = s.quote.rows.map(line=>line[channel].total);
      if (!values.length || values.some(x=>x===null)) return null;
      const sum = values.reduce((n,v)=>n+v,0);
      if (!Number.isSafeInteger(sum)) throw Error('TOTAL_RANGE');
      return sum;
    };
    const a=total('A'), b=total('B');
    return {aCNY:a===null?null:yuan(a), bCNY:b===null?null:yuan(b),
      differenceCNY:a===null||b===null?null:(b<a?'-':'')+yuan(Math.abs(b-a)),
      basis:'IDENTICAL_BOM_CHANNELS',priceValidity:'UNVERIFIED',allowPurchase:false};
  }
  const oldLines = baseline.rows.map(summarize);
  try {
    for (const [board, parts] of saved) {
      board.parts = parts.map(p=>({...p}));
      for (const {ref, old, next} of edits) {
        const found = board.parts.filter(p=>p.ref === ref && !p.dnp);
        if (!allowed.includes(ref) || found.length !== 1) throw Error('EDIT_REF');
        const p = found[0];
        if (p.supplier !== old.Supplier || p.value !== old.Nominal || p.mpn !== old.Value)
          throw Error('EDIT_BASE');
        Object.assign(p,{supplier:next.Supplier, mpn:next.Value, value:next.Nominal});
      }
    }
    const updated = compare(id,args);
    const result = updated.rows.map((s,i)=>{
      const old = baseline.rows[i];
      if (old.t !== s.t) throw Error('EDIT_TIER');
      const delta = old.cost === null || s.cost === null ? null : s.cost - old.cost;
      return {...unpack(s), previousCNY:rows[i].totalCNY,
        deltaCNY:delta === null ? null : (delta<0?'-':'')+yuan(Math.abs(delta)),
        beforeLines:oldLines[i], lines:summarize(s), sameBoard:sameBoard(s)};
    });
    return {rows:result, comparison:updated.scope};
  } finally {
    for (const [board,parts] of saved) board.parts = parts;
  }
};
// Shared by the interactive view and the server-side preview worker.
export const THEME_VERSION = 'analysis-default/1';
export const PALETTE = ['#2563eb','#0f766e','#c05621','#7c3aed','#b91c1c','#0369a1','#a16207','#be185d'];
export const INTERACTIONS = ['tooltip','select','zoom','legend'];
export function effectiveSpec(spec, rows, profile, options = {}) {
  const result = JSON.parse(JSON.stringify(spec));
  const overrides = options.overrides || {};
  if(overrides.title)result.title=overrides.title;
  result.$schema = 'https://vega.github.io/schema/vega-lite/v6.json';
  result.data = {name:'chart_data'};
  result.datasets = {chart_data:rows};
  result.width = result.width || 700; result.height = result.height || 360;
  const mark = typeof result.mark === 'string' ? {type:result.mark} : result.mark;
  const interactions = options.interactions || ['tooltip'];
  result.mark = {...mark, tooltip:interactions.includes('tooltip')};
  result.config = {
    background:'#ffffff', font:'Arial, sans-serif',
    padding:20, view:{stroke:null},
    title:{anchor:'start',fontSize:19,fontWeight:600,offset:20,color:'#1c293b'},
    axis:{titleFontSize:13,labelFontSize:overrides.font_size || 12,labelColor:'#475569',titleColor:'#334155',gridColor:'#e8edf3',domainColor:'#cbd5e1',tickColor:'#cbd5e1',labelLimit:140,titlePadding:12},
    axisX:{labelAngle:0,labelOverlap:'greedy'},
    legend:{orient:overrides.legend_orient || 'bottom',titleFontSize:12,labelFontSize:12,padding:12},
    range:{category:PALETTE},
    mark:{color:overrides.accent_color || PALETTE[0]},
    bar:{cornerRadiusEnd:3,continuousBandSize:26}, line:{strokeWidth:2.5}, point:{size:65,filled:true,opacity:0.85},
    numberFormat:',.2~f',
  };
  const color = result.encoding?.color;
  if(color?.field && ['nominal','ordinal'].includes(color.type) && options.color_domain?.length){
    result.encoding.color={...color,scale:{domain:options.color_domain,range:options.color_range}};
  }
  result.params = [];
  if(interactions.includes('select')){
    const definitions=Object.values(result.encoding).flat();
    const aggregated=definitions.some(d=>d?.aggregate);
    // Aggregation discards source row IDs. Select displayed groups through their
    // encoded dimensions so a grouped mark never masquerades as one input row.
    const groupChannels=['x','y','color','size'].filter(c=>result.encoding[c]?.field&&!result.encoding[c].aggregate);
    const projection=aggregated?{encodings:groupChannels}:{fields:['__row_id']};
    result.params.push({name:'chart_pick',select:{type:'point',...projection,on:'click',clear:'dblclick'}});
    result.encoding.opacity={condition:{param:'chart_pick',value:1},value:0.25};
  }
  if(interactions.includes('zoom'))result.params.push({name:'chart_zoom',select:{type:'interval',encodings:['x','y']},bind:'scales'});
  if(interactions.includes('legend') && color?.field){
    result.params.push({name:'chart_legend',select:{type:'point',fields:[color.field]},bind:'legend'});
    result.encoding.opacity={condition:{param:'chart_legend',value:1},value:0.2};
  }
  // Never interpret dates using a guessed display locale.
  if(!interactions.includes('tooltip'))delete result.encoding.tooltip;
  if(interactions.includes('tooltip') && !result.encoding.tooltip)result.encoding.tooltip = Object.entries(result.encoding)
    .filter(([key,value])=>['x','y','color','size'].includes(key)&&value?.field)
    .map(([,value])=>({field:value.field,type:value.type,title:value.title||value.field,...(value.aggregate?{aggregate:value.aggregate}:{})}));
  return result;
}

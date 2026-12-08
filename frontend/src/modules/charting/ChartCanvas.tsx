import {useEffect,useRef,useState} from 'react';
import type {VisualizationSpec} from 'vega-embed';
export default function ChartCanvas({spec}:{spec:Record<string,unknown>}){
 const ref=useRef<HTMLDivElement>(null);const [error,setError]=useState('');
 useEffect(()=>{
  const element=ref.current;if(!element)return;
  let active=true;let dispose:(()=>void)|undefined;setError('');
  void import('vega-embed').then(async({default:embed})=>{
   if(!active)return;
   const result=await embed(element,spec as VisualizationSpec,{actions:false,renderer:'svg'});
   if(!active){result.finalize();return;}
   dispose=()=>result.finalize();
  }).catch(e=>{if(active)setError(String(e));});
  return()=>{active=false;dispose?.();};
 },[spec]);
 return <div className="charting-figure"><div ref={ref}/>{error&&<p role="alert" className="charting-error">图表无法渲染：{error}</p>}</div>;
}

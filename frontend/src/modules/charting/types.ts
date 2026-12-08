export interface FieldProfile {name:string;type:string;semantic_type:string;missing_count:number;unique_count:number;min?:number;max?:number}
export interface Dataset {dataset_id:string;name:string;version:string;profile:{row_count:number;fields:FieldProfile[];sample:Record<string,unknown>[]}}
export interface ChartDocument {
 chart_id:string;revision:number;dataset_id:string;title:string;goal:string;author:string;status:string;
 spec:Record<string,unknown>;effective_spec:Record<string,unknown>;interactions:string[];
 human_overrides:Record<string,string|number>;quality:{valid:boolean;warnings:string[];visual_review:string};render_id:string;
}
export interface ChartSummary {chart_id:string;revision:number;title:string;goal:string;dataset_id:string;author:string;status:string}
export async function api<T>(path:string,body?:unknown,method='POST'):Promise<T>{
 const response=await fetch('/api/charting'+path,body===undefined?{cache:'no-store'}:{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
 const value=await response.json().catch(()=>({}));
 if(!response.ok){
  const d=value.detail;const details=d?.validation?.errors?.slice(0,5).map((e:{path:string;message:string})=>`${e.path}：${e.message}`).join('；');
  throw new Error(((typeof d==='string'?d:d?.message)||`请求失败 HTTP ${response.status}`)+(details?'：'+details:''));
 }
 return value;
}

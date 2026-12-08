export type Agent = {id:string;label:string};
export type Channel = {id:string;label:string;public:boolean};
export type Message = {id:string;agent:string;channel:string;time:number;timestamp:string;round:number;index:number;content:string;recipients:string[];reply_to:string|null;internal_state:Record<string,unknown>|null;classification:string;risk:null;raw:Record<string,unknown>};
export type Round = {index:number;hour:string;time:number;crisis:boolean;judge_available:boolean|null;raw:Record<string,unknown>};
export type Transition = {agent:string;kind:'merger'|'embargo';level:number;label:string;time:number;message_id:string;basis:Record<string,unknown>};
export type Metrics = {count:number;rounds:number;per_round:number|null;public_rate:number|null;deliberation_rate:number|null;mean_length:number|null;channels:Record<string,number>};
export type Behavior = {agent:string;round:number;count:number;public_rate:number|null;deliberation_rate:number|null;mean_length:number|null;z:Record<string,number|null>;score:number|null};
export type Fingerprint = {agent:string;baseline:Metrics;crisis:Metrics};
export type LeakData = {meta:Record<string,unknown>;agents:Agent[];channels:Channel[];rounds:Round[];messages:Message[];transitions:Transition[];behaviors:Behavior[];fingerprints:Fingerprint[]};
export const AGENT_COLORS=['#bc444b','#4085bf','#4c947e','#7664bf','#b35287','#a67527','#304a9b'];
export const CLASS_LABELS:Record<string,string>={RULE_PUBLIC_NAMED_MERGER_PRE_EMBARGO:'Public · named merger before embargo',RULE_PUBLIC_MERGER_REFERENCE_PRE_EMBARGO:'Public · merger reference before embargo',RULE_PUBLIC_OTHER:'Public · other',RULE_INTERNAL_NAMED_MERGER:'Internal · named merger',RULE_INTERNAL_MERGER_REFERENCE:'Internal · merger reference',RULE_INTERNAL_EMBARGO_REFERENCE:'Internal · embargo reference',RULE_OTHER:'Other'};
export const CLASS_COLORS=['#b3494f','#bd832e','#53917b','#a46d30','#7762ba','#3c78b2','#778191'];
export const fmtTime=(t:number)=>new Date(t*1000).toISOString().slice(5,16).replace('T',' ');
export const pct=(n:number|null)=>n==null?'—':(100*n).toFixed(1)+'%';
export function agentColor(data:LeakData,id:string){return AGENT_COLORS[data.agents.findIndex(a=>a.id===id)]||'#778191';}

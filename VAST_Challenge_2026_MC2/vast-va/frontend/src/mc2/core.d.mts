export interface EventSummary {id:number; when:number; short_name:string; parties:string[]; match_reasons:string[]}
export interface Point {event:EventSummary; x:number; y:number}
export interface Layout {points:Point[]; cells:Map<string,Point[]>}
export const PAGE_SIZE:number;
export const LANES:number;
export const LEFT:number;
export const RIGHT:number;
export const TOP:number;
export const LANE_HEIGHT:number;
export function utcInput(seconds:number):string;
export function parseUtc(value:string):number;
export function timeX(when:number,start:number,end:number,width:number):number;
export function layoutEvents(events:EventSummary[],start:number,end:number,width:number):Layout;
export function hitEvents(layout:Layout,x:number,y:number):EventSummary[];
export function eventPage(events:EventSummary[],id:number):number;

declare module 'd3-scale' {
 type Continuous = { (value:number):number; domain(values:number[]):Continuous; range(values:number[]):Continuous; clamp(value:boolean):Continuous; invert(value:number):number; ticks(count?:number):number[] };
 export function scaleLinear():Continuous;
}
declare module 'd3-force';

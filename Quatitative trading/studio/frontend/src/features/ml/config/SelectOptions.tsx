import type {ReactNode} from 'react';
export interface SelectOption {value:string;label:string;disabled?:boolean}
export function SelectOptions({options}:{options:readonly SelectOption[]}):ReactNode{
 return options.map(option=><option key={option.value} value={option.value} disabled={option.disabled}>{option.label}</option>);
}

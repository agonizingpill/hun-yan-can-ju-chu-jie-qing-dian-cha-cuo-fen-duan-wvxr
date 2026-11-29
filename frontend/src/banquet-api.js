import {awaitCompute,request} from './api.js';
export const room = {
  layout:()=>request('/room'), place:body=>request('/room/placement',body),
  clear:code=>request('/room/'+code+'/clear',{}),
  counts:()=>request('/counts'), drafts:()=>request('/counts/drafts'),
  proposal:body=>request('/counts/review',body),
  result:awaitCompute, sign:body=>request('/counts/sign',body),
  issues:()=>request('/custody'), assign:(code,body)=>request('/custody/'+code+'/assign',body),
  resolve:(code,body)=>request('/custody/'+code+'/resolve',body),
  transfers:()=>request('/transfers'), transfer:body=>request('/transfers',body),
  ack:body=>request('/transfers/ack',body),
};

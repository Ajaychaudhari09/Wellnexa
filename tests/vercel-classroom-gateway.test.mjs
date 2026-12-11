import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createHmac} from 'node:crypto';
import {admit, proxy, validGrant} from '../frontend/src/server/classroom-gateway.mjs';

const env={WELLNEXA_VERCEL_CLASSROOM:'1', VERCEL_ENV:'preview',
  WELLNEXA_CLASSROOM_LINK_SECRET:'11'.repeat(32), WELLNEXA_CLASSROOM_ACCESS_CODE:'d'.repeat(32)};
const now=Math.floor(Date.now()/1000);
const expires=now+36*3600;
const sign=stamp=>stamp+'.'+createHmac('sha256',Buffer.from(env.WELLNEXA_CLASSROOM_LINK_SECRET,'hex')).update('wellnexa-vercel-classroom-v1:'+stamp).digest('hex');
const ticket=sign(expires);
const origin='https://classroom-preview.example.invalid';
const gate=(now+8*3600)+'.'+'1'.repeat(64);
const jar='wn_college_access='+gate+'; wn_exam_launch='+ticket+'; wn_access=synthetic; wn_refresh=synthetic; real_session=discard';
test('preview admits a valid private ticket without returning the standing classroom code', async()=>{
  const request=new Request(origin+'/demo-entry?ticket='+ticket);
  const response=await admit(request,env,async(u,opts)=>{
    assert.equal(u,'https://wellnexa-college-demo.onrender.com/demo-access');
    assert.equal(opts.body.get('code'),env.WELLNEXA_CLASSROOM_ACCESS_CODE);
    return new Response(null,{status:303,headers:{'set-cookie':'wn_college_access='+gate+'; Path=/; Secure; HttpOnly'}});
  });
  assert.equal(response.headers.get('location'),'/workspace');
  assert.equal(response.status,303);
  assert.equal(response.headers.get('referrer-policy'),'no-referrer');
  assert.equal(response.headers.getSetCookie().length,2);
  assert(response.headers.getSetCookie().every(v=>v.includes('HttpOnly')&&v.includes('Secure')&&!v.includes(env.WELLNEXA_CLASSROOM_ACCESS_CODE)));
  assert.equal((await admit(request,{...env,VERCEL_ENV:'production'},()=>assert.fail())).status,404);
  assert.equal((await admit(new Request(origin+'/demo-entry?ticket=bad'),env,()=>assert.fail())).status,404);
  assert(validGrant(ticket,env.WELLNEXA_CLASSROOM_LINK_SECRET,now));
  assert(!validGrant(ticket,env.WELLNEXA_CLASSROOM_LINK_SECRET,expires+1));
  assert(!validGrant(sign(now+49*3600),env.WELLNEXA_CLASSROOM_LINK_SECRET,now));
  const ages=response.headers.getSetCookie().map(v=>Number(/Max-Age=(\d+)/i.exec(v)?.[1]));
  assert(ages[0]<=8*3600 && ages[0]>7*3600 && ages[1]>35*3600);
});
test('proxy forwards only demo cookies and never accepts cross-origin writes or Admin routes', async()=>{
  const req=(method='GET',o=origin,c=jar)=>new Request(origin+'/api/demo/doctor',{method,headers:{origin:o,cookie:c,'x-wellnexa-request':'1'}});
  for (const route of [['admin'],['internal','account-mail'],['demo','..','admin']])
    assert.equal((await proxy(req(),route,env,()=>assert.fail())).status,404);
  assert.equal((await proxy(req('POST','https://foreign.example.invalid'),['demo','doctor'],env,()=>assert.fail())).status,403);
  assert.equal((await proxy(req('GET',origin,''),['demo','doctor'],env,()=>assert.fail())).status,401);
  const response=await proxy(req('POST'),['demo','doctor'],env,async(u,opts)=>{
    assert.equal(u.href,'https://wellnexa-college-demo.onrender.com/api/demo/doctor');
    assert.equal(opts.headers.get('origin'),'https://wellnexa-college-demo.onrender.com');
    assert(!opts.headers.get('cookie').includes('real_session'));
    assert(!opts.headers.get('cookie').includes('wn_exam_launch'));
    const headers=new Headers({'content-type':'application/json'});
    headers.append('set-cookie','wn_access=synthetic; Path=/api; HttpOnly; SameSite=None');
    headers.append('set-cookie','another_cookie=no; Path=/');
    return new Response('{}',{status:200,headers});
  });
  assert.equal(response.status,200);
  assert.deepEqual(response.headers.getSetCookie(),['wn_access=synthetic; Path=/api; HttpOnly; SameSite=Strict; Secure']);
});

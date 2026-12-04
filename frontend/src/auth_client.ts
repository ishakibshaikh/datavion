let bearer: string | null = null;

export function accessToken(){return bearer;}
export function setAccessToken(value:string|null){bearer=value;}
export async function authenticatedFetch(url:string,init?:RequestInit):Promise<Response>{
  const headers=new Headers(init?.headers);
  if(bearer)headers.set('Authorization','Bearer '+bearer);
  return fetch(url,{...init,headers,cache:'no-store'});
}
export async function secureApi<T>(path:string,init?:RequestInit):Promise<T>{
  const r=await authenticatedFetch('/api'+path,init);
  const response=await r.json();
  if(!r.ok)throw Error(typeof response.detail==='string'?response.detail:'Request failed');
  return response as T;
}
export function sendJson(body:unknown):RequestInit{
  return {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)};
}

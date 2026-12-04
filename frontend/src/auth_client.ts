let bearer: string | null = null;
let unauthorized: (()=>void) | null = null;

export function accessToken(){return bearer;}
export function setAccessToken(value:string|null){bearer=value;}
export function setUnauthorizedHandler(handler:(()=>void)|null){unauthorized=handler;}
export async function authenticatedFetch(url:string,init?:RequestInit):Promise<Response>{
  const submittedToken=bearer;
  const headers=new Headers(init?.headers);
  if(submittedToken)headers.set('Authorization','Bearer '+submittedToken);
  const result=await fetch(url,{...init,headers,cache:'no-store'});
  if(result.status===401 && submittedToken && submittedToken===bearer){
    bearer=null;
    unauthorized?.();
  }
  return result;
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

import React,{useEffect,useState} from 'react';
import {secureApi,sendJson,setAccessToken,setUnauthorizedHandler} from './auth_client';

type Actor={id:string;username:string;organization_id:string;role:string};
type Organization={id:string;name:string;role:string};
type Member={id:string;username:string;role:string};
type Audit={id:number;created:number;actor_id:string;action:string;target:string};

export function AuthGate({children}:{children:(role:string,orgId:string)=>React.ReactNode}){
  const [ready,setReady]=useState(false);
  const [required,setRequired]=useState(false);
  const [initialized,setInitialized]=useState(false);
  const [actor,setActor]=useState<Actor|null>(null);
  const [username,setUsername]=useState('');
  const [password,setPassword]=useState('');
  const [setupToken,setSetupToken]=useState('');
  const [orgName,setOrgName]=useState('Datavion workspace');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [orgs,setOrgs]=useState<Organization[]>([]);
  const [members,setMembers]=useState<Member[]>([]);
  const [audit,setAudit]=useState<Audit[]>([]);
  const [newMember,setNewMember]=useState('');
  const [newPassword,setNewPassword]=useState('');
  const [newRole,setNewRole]=useState('viewer');
  const [newOrg,setNewOrg]=useState('');
  const [showAdmin,setShowAdmin]=useState(false);
  const [currentPassword,setCurrentPassword]=useState('');
  const [updatedPassword,setUpdatedPassword]=useState('');
  const [inviteName,setInviteName]=useState('');
  const [inviteRole,setInviteRole]=useState('viewer');
  const [retentionDays,setRetentionDays]=useState(90);
  useEffect(()=>{
    setUnauthorizedHandler(()=>{
      setActor(null);setMembers([]);setAudit([]);setShowAdmin(false);
    });
    return ()=>setUnauthorizedHandler(null);
  },[]);
  useEffect(()=>{
    let mounted=true;
    void secureApi<{required:boolean;initialized:boolean}>('/auth/state')
      .then(state=>{if(mounted){setRequired(state.required);
        setInitialized(state.initialized);setReady(true);}})
      .catch(e=>{if(mounted){setError(String(e));setReady(true);}});
    return()=>{mounted=false;setAccessToken(null);};
  },[]);
  async function submit(task:()=>Promise<void>){
    setBusy(true);setError('');
    try{await task();}catch(e){setError(String(e));}
    finally{setBusy(false);}
  }
  async function enter(token:string){
    setAccessToken(token);
    try{
      const me=await secureApi<Actor>('/auth/me');
      setActor(me);
      setPassword('');setSetupToken('');
      setOrgs(await secureApi<Organization[]>('/auth/orgs'));
    }catch(e){setAccessToken(null);throw e;}
  }
  async function logout(){
    await secureApi('/auth/logout',{method:'POST'}).catch(()=>null);
    setAccessToken(null);setActor(null);
    setMembers([]);setAudit([]);setShowAdmin(false);
  }
  async function refreshAdmin(){
    const [people,events]=await Promise.all([
      secureApi<Member[]>('/auth/members'),secureApi<Audit[]>('/auth/audit?limit=50')]);
    setMembers(people);setAudit(events);
  }
  if(!ready)return <main className="auth-screen"><p role="status">Checking local workspace access…</p></main>;
  if(!required)return <>{children('owner','local')}</>;
  if(!actor)return <main className="auth-screen"><section aria-label="Datavion sign in">
    <h1>Datavion secure workspace</h1>
    <p>Local authenticated organization mode. Use your workspace account.</p>
    {error&&<p role="alert" className="error">{error}</p>}
    <form onSubmit={e=>{e.preventDefault();void submit(async()=>{
      if(!initialized){
        await secureApi('/auth/bootstrap',sendJson({
          setup_token:setupToken,username,password,organization:orgName}));
        setInitialized(true);
      }
      const response=await secureApi<{access_token:string}>('/auth/login',
        sendJson({username,password}));
      await enter(response.access_token);
    });}}>
      {!initialized&&<>
        <label>Organization name<input aria-label="Organization name" value={orgName}
          onChange={e=>setOrgName(e.target.value)} required/></label>
        <label>One-time setup token<input aria-label="One-time setup token" type="password"
          value={setupToken} onChange={e=>setSetupToken(e.target.value)} required/></label>
      </>}
      <label>Username<input aria-label="Username" autoComplete="username"
        value={username} onChange={e=>setUsername(e.target.value)} required/></label>
      <label>Password<input aria-label="Password" autoComplete={initialized?'current-password':'new-password'}
        type="password" value={password} onChange={e=>setPassword(e.target.value)} required/></label>
      <button disabled={busy}>{initialized?'Sign in':'Initialize secure workspace'}</button>
    </form>
    <p className="muted">Sessions are stored in memory only. Refreshing the page signs you out.
      Administrator setup is available once; keep the setup secret out of the repository.</p>
  </section></main>;
  const admin=actor.role==='admin'||actor.role==='owner';
  return <>
    <section aria-label="Organization session" className="auth-session">
      <strong>{actor.username}</strong>
      <span>{actor.role}</span>
      <label>Active organization <select aria-label="Active organization"
        value={actor.organization_id} onChange={e=>void submit(async()=>{
          const response=await secureApi<{access_token:string}>('/auth/switch',
            sendJson({org_id:e.target.value}));
          setAccessToken(response.access_token);
          await enter(response.access_token);
          setShowAdmin(false);setMembers([]);setAudit([]);
          // Root App is keyed to the selected org by the caller.
        })}>
        {orgs.map(org=><option key={org.id} value={org.id}>{org.name}</option>)}
      </select></label>
      {admin&&<button type="button" onClick={()=>void submit(async()=>{
        if(!showAdmin)await refreshAdmin();
        setShowAdmin(!showAdmin);
      })}>Organization administration</button>}
      <button type="button" onClick={()=>void logout()}>Sign out</button>
    </section>
    {error&&<p role="alert" className="error">{error}</p>}
    <section aria-label="Password and session controls" className="auth-password">
      <form onSubmit={e=>{e.preventDefault();void submit(async()=>{
        await secureApi('/auth/password',{
          method:'PUT',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({
            current_password:currentPassword,new_password:updatedPassword})});
        setCurrentPassword('');setUpdatedPassword('');
        setAccessToken(null);setActor(null);setShowAdmin(false);
      });}}>
        <details>
          <summary>Change password</summary>
          <label>Current password<input type="password" autoComplete="current-password"
            aria-label="Current account password" value={currentPassword}
            onChange={e=>setCurrentPassword(e.target.value)} required/></label>
          <label>New password<input type="password" minLength={12}
            autoComplete="new-password" aria-label="New account password"
            value={updatedPassword} onChange={e=>setUpdatedPassword(e.target.value)} required/></label>
          <button disabled={busy}>Change password and sign out all sessions</button>
        </details>
      </form>
    </section>
    {showAdmin&&admin&&<section className="auth-admin" aria-label="Organization administration">
      <h2>Organization administration</h2>
      <p>Only organization administrators can manage membership and audit activity.</p>
      <h3>Members</h3>
      <ul>{members.map(member=><li key={member.id}>
        <strong>{member.username}</strong> ({member.role})
        <select aria-label={'Role for '+member.username} value={member.role}
          onChange={e=>void submit(async()=>{
            await secureApi('/auth/members/'+encodeURIComponent(member.id),{
              method:'PATCH',headers:{'Content-Type':'application/json'},
              body:JSON.stringify({role:e.target.value})});
            await refreshAdmin();
          })}>
          {['viewer','editor','admin',...(actor.role==='owner'?['owner']:[])].map(role=>
            <option key={role} value={role}>{role}</option>)}
        </select>
        <button type="button" disabled={member.id===actor.id}
          onClick={()=>void submit(async()=>{
            await secureApi('/auth/members/'+encodeURIComponent(member.id),{method:'DELETE'});
            await refreshAdmin();
          })}>Remove</button>
      </li>)}</ul>
      <form onSubmit={e=>{e.preventDefault();void submit(async()=>{
        await secureApi('/auth/members',sendJson({
          username:newMember,password:newPassword,role:newRole}));
        setNewMember('');setNewPassword('');
        await refreshAdmin();
      });}}>
        <h3>Create local account</h3>
        <input aria-label="New username" placeholder="New username" required
          value={newMember} onChange={e=>setNewMember(e.target.value)}/>
        <input aria-label="New password" type="password" placeholder="Password (12+ characters)"
          minLength={12} required value={newPassword}
          onChange={e=>setNewPassword(e.target.value)}/>
        <select aria-label="New member role" value={newRole}
          onChange={e=>setNewRole(e.target.value)}>
          {['viewer','editor','admin'].map(role=><option key={role} value={role}>{role}</option>)}
        </select>
        <button disabled={busy}>Create member</button>
      </form>
      <form onSubmit={e=>{e.preventDefault();void submit(async()=>{
        await secureApi('/auth/orgs',sendJson({name:newOrg}));
        setOrgs(await secureApi<Organization[]>('/auth/orgs'));
        setNewOrg('');
      });}}>
        <h3>Create another organization</h3>
        <input aria-label="New organization name" value={newOrg}
          onChange={e=>setNewOrg(e.target.value)} required/>
        <button disabled={busy}>Create organization</button>
      </form>
      <form onSubmit={e=>{e.preventDefault();void submit(async()=>{
        await secureApi('/auth/members/invite',sendJson({
          username:inviteName,role:inviteRole}));
        setInviteName('');await refreshAdmin();
      });}}>
        <h3>Add existing local account to this organization</h3>
        <input aria-label="Existing account username" value={inviteName}
          onChange={e=>setInviteName(e.target.value)} required/>
        <select aria-label="Existing member role" value={inviteRole}
          onChange={e=>setInviteRole(e.target.value)}>
          {['viewer','editor','admin'].map(role=><option value={role} key={role}>{role}</option>)}
        </select>
        <button disabled={busy}>Add existing account</button>
      </form>
      <form onSubmit={e=>{e.preventDefault();void submit(async()=>{
        await secureApi('/auth/retention',sendJson({days:retentionDays}));
        await refreshAdmin();
      });}}>
        <h3>Audit retention</h3>
        <p>Prune only this organization's audit records older than the selected days.</p>
        <label>Retention days
          <input aria-label="Audit retention days" type="number" min={7} max={365}
            value={retentionDays} onChange={e=>setRetentionDays(Number(e.target.value))}/>
        </label>
        <button disabled={busy}>Apply audit retention</button>
      </form>
      <h3>Recent audit events</h3>
      <button onClick={()=>void submit(refreshAdmin)}>Refresh audit</button>
      <ol>{audit.map(event=><li key={event.id}>
        {event.action} · {event.target} · {new Date(event.created*1000).toLocaleString()}
      </li>)}</ol>
      <p>Audit retention can be managed through the protected API.
        Do not include passwords, schema definitions or personal data in audit events.</p>
    </section>}
    {children(actor.role,actor.organization_id)}
  </>;
}

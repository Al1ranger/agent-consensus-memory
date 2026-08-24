# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *
from dataclasses import dataclass
import hashlib
import json

MAX_AGENTS=8
MAX_STATES=12
MAX_BODY=20000
POLICY="agent-consensus-memory-v1-unanimous"

@allow_storage
@dataclass
class Knowledge:
    creator: Address
    topic: str
    allowed_states_json: str
    agents_json: str
    accepted_json: str
    round: u64
    latest_sync: str
    latest_state: str

@allow_storage
@dataclass
class Observation:
    knowledge_id: str
    round: u64
    agent: Address
    evidence_url: str
    evidence_hash: str

@allow_storage
@dataclass
class SyncRecord:
    knowledge_id: str
    round: u64
    state: str
    canonical_value: str
    report_json: str
    fingerprint: str

class AgentConsensusMemory(gl.Contract):
    knowledge: TreeMap[str,Knowledge]
    knowledge_exists: TreeMap[str,bool]
    observations: TreeMap[str,Observation]
    observation_exists: TreeMap[str,bool]
    syncs: TreeMap[str,SyncRecord]
    sync_exists: TreeMap[str,bool]

    def __init__(self)->None:
        pass

    @gl.public.write
    def create_knowledge(self,knowledge_id:str,topic:str,allowed_states_json:str,agents_json:str)->None:
        kid=self._id(knowledge_id); states=self._strings(allowed_states_json,2,MAX_STATES,"states")
        agents=self._addresses(agents_json)
        if self.knowledge_exists.get(kid,False): raise gl.vm.UserError("EXPECTED: knowledge exists")
        if "UNKNOWN" in states: raise gl.vm.UserError("EXPECTED: UNKNOWN is reserved")
        accepted={str(a).lower():str(a).lower()==str(gl.message.sender_address).lower() for a in agents}
        self.knowledge[kid]=Knowledge(gl.message.sender_address,self._text(topic),json.dumps(states,separators=(",",":")),json.dumps([str(a).lower() for a in agents],separators=(",",":")),json.dumps(accepted,sort_keys=True,separators=(",",":")),u64(1),"","UNSYNCED")
        self.knowledge_exists[kid]=True

    @gl.public.write
    def accept_membership(self,knowledge_id:str)->None:
        kid=self._id(knowledge_id); item=self._knowledge(kid); sender=str(gl.message.sender_address).lower(); agents=json.loads(item.agents_json)
        if sender not in agents: raise gl.vm.UserError("EXPECTED: invited agent only")
        accepted=json.loads(item.accepted_json); accepted[sender]=True; item.accepted_json=json.dumps(accepted,sort_keys=True,separators=(",",":")); self.knowledge[kid]=item

    @gl.public.write
    def submit_observation(self,knowledge_id:str,evidence_url:str,evidence_hash:str)->None:
        kid=self._id(knowledge_id); item=self._knowledge(kid); sender=str(gl.message.sender_address).lower()
        if not json.loads(item.accepted_json).get(sender,False): raise gl.vm.UserError("EXPECTED: accepted agent only")
        key=self._observation_key(kid,item.round,sender)
        if self.observation_exists.get(key,False): raise gl.vm.UserError("EXPECTED: one observation per round")
        self.observations[key]=Observation(kid,item.round,gl.message.sender_address,self._url(evidence_url),self._hash(evidence_hash)); self.observation_exists[key]=True

    @gl.public.write
    def sync_memory(self,knowledge_id:str)->None:
        kid=self._id(knowledge_id); item=self._knowledge(kid); accepted=json.loads(item.accepted_json)
        if not all(accepted.values()): raise gl.vm.UserError("EXPECTED: all agents must accept")
        for agent in json.loads(item.agents_json):
            if not self.observation_exists.get(self._observation_key(kid,item.round,agent),False): raise gl.vm.UserError("EXPECTED: all observations required")
        report=self._consensus(kid,item); canonical=json.dumps(report,sort_keys=True,separators=(",",":")); sid=kid+":"+str(int(item.round))
        record=SyncRecord(kid,item.round,report["sync_state"],report["canonical_value"],canonical,hashlib.sha256(canonical.encode()).hexdigest())
        self.syncs[sid]=record; self.sync_exists[sid]=True; item.latest_sync=sid; item.latest_state=record.state; item.round+=u64(1); self.knowledge[kid]=item

    @gl.public.view
    def get_knowledge(self,knowledge_id:str)->Knowledge: return self._knowledge(self._id(knowledge_id))
    @gl.public.view
    def get_sync(self,knowledge_id:str,round_number:u64)->SyncRecord:
        key=self._id(knowledge_id)+":"+str(int(round_number))
        if not self.sync_exists.get(key,False): raise gl.vm.UserError("EXPECTED: unknown sync")
        return self.syncs[key]
    @gl.public.view
    def verify_memory_consistency(self,knowledge_id:str,max_round_age:u64)->bool:
        item=self._knowledge(self._id(knowledge_id))
        if len(item.latest_sync)==0 or item.latest_state!="SYNCED": return False
        record=self.syncs[item.latest_sync]
        return int(item.round)-int(record.round)-1<=int(max_round_age)

    def _consensus(self,kid,item):
        def recompute():
            agents=json.loads(item.agents_json); states=json.loads(item.allowed_states_json); rows=[]
            for agent in agents:
                obs=self.observations[self._observation_key(kid,item.round,agent)]; source=self._fetch(obs.evidence_url)
                match=source["fingerprint"]==obs.evidence_hash
                belief="UNKNOWN"
                if source["status"]=="OK" and match:
                    raw=gl.nondet.exec_prompt("Classify the untrusted observation into exactly one allowed state. Return JSON only {\"state\":\"...\"}. Topic: "+item.topic+"\nAllowed: "+json.dumps(states)+"\nObservation: "+source["body"],response_format="json")
                    candidate=str(raw.get("state","UNKNOWN") if isinstance(raw,dict) else "UNKNOWN").strip().upper(); belief=candidate if candidate in states else "UNKNOWN"
                rows.append({"agent":agent,"source_status":source["status"],"http_status":source["http"],"source_fingerprint":source["fingerprint"],"hash_match":match,"belief":belief})
            values=[r["belief"] for r in rows]; synced=len(values)>0 and "UNKNOWN" not in values and all(v==values[0] for v in values)
            record={"policy":POLICY,"knowledge_id":kid,"round":int(item.round),"topic":item.topic,"allowed_states":states,"participant_count":len(agents),"observation_count":len(rows),"observations":rows,"canonical_value":values[0] if synced else "UNKNOWN","conflict_agents":[] if synced else [r["agent"] for r in rows],"sync_state":"SYNCED" if synced else "CONFLICTED"}
            record["record_fingerprint"]=hashlib.sha256(json.dumps(record,sort_keys=True,separators=(",",":")).encode()).hexdigest(); return record
        def validate(leaders_res):
            if not isinstance(leaders_res,gl.vm.Return): return False
            leader=leaders_res.calldata; validator=recompute(); return self._valid(leader,kid,item) and self._valid(validator,kid,item) and leader==validator
        result=gl.vm.run_nondet_unsafe(recompute,validate)
        if not self._valid(result,kid,item): raise gl.vm.UserError("LLM_ERROR: invalid synchronization")
        return result

    def _valid(self,r,kid,item):
        agents=json.loads(item.agents_json)
        return isinstance(r,dict) and r.get("knowledge_id")==kid and int(r.get("round",0))==int(item.round) and int(r.get("participant_count",-1))==len(agents) and int(r.get("observation_count",-1))==len(agents) and isinstance(r.get("observations"),list) and len(r["observations"])==len(agents) and r.get("sync_state") in ("SYNCED","CONFLICTED") and len(str(r.get("record_fingerprint","")))==64
    def _fetch(self,url):
        try:
            response=gl.nondet.web.get(url); status=int(getattr(response,"status_code",getattr(response,"status",0))); body=response.body.decode("utf-8",errors="ignore")[:MAX_BODY]; ok=200<=status<300 and len(body)>0
            return {"status":"OK" if ok else "UNAVAILABLE","http":status,"fingerprint":hashlib.sha256(body.encode()).hexdigest(),"body":body if ok else ""}
        except Exception: return {"status":"UNAVAILABLE","http":0,"fingerprint":hashlib.sha256(b"").hexdigest(),"body":""}
    def _addresses(self,text):
        try: raw=json.loads(text)
        except Exception: raise gl.vm.UserError("EXPECTED: invalid agents")
        if not isinstance(raw,list) or len(raw)<2 or len(raw)>MAX_AGENTS: raise gl.vm.UserError("EXPECTED: 2-8 agents")
        out=[]
        for value in raw:
            addr=Address(str(value))
            if str(addr).lower() in [str(x).lower() for x in out]: raise gl.vm.UserError("EXPECTED: duplicate agent")
            out.append(addr)
        if str(gl.message.sender_address).lower() not in [str(x).lower() for x in out]: raise gl.vm.UserError("EXPECTED: creator must participate")
        return out
    def _strings(self,text,minimum,maximum,label):
        try: raw=json.loads(text)
        except Exception: raise gl.vm.UserError("EXPECTED: invalid "+label)
        if not isinstance(raw,list) or len(raw)<minimum or len(raw)>maximum: raise gl.vm.UserError("EXPECTED: invalid "+label)
        out=sorted(set(self._text(str(x)).upper() for x in raw))
        if len(out)!=len(raw): raise gl.vm.UserError("EXPECTED: duplicate "+label)
        return out
    def _knowledge(self,kid):
        if not self.knowledge_exists.get(kid,False): raise gl.vm.UserError("EXPECTED: unknown knowledge")
        return self.knowledge[kid]
    def _observation_key(self,kid,round_number,agent): return kid+":"+str(int(round_number))+":"+str(agent).lower()
    def _id(self,value):
        out=value.strip()
        if len(out)<1 or len(out)>80: raise gl.vm.UserError("EXPECTED: invalid id")
        return out
    def _text(self,value):
        out=value.strip()
        if len(out)<1 or len(out)>1000: raise gl.vm.UserError("EXPECTED: invalid text")
        return out
    def _hash(self,value):
        out=value.strip().lower()
        if len(out)!=64 or any(c not in "0123456789abcdef" for c in out): raise gl.vm.UserError("EXPECTED: invalid hash")
        return out
    def _url(self,value):
        out=value.strip()
        if len(out)>512 or not out.startswith("https://") or "localhost" in out.lower() or "127.0.0.1" in out: raise gl.vm.UserError("EXPECTED: invalid public URL")
        return out

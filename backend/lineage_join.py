"""Fail-closed, source-spanned projection/transform lineage for small SQL view subset.

Only explicitly qualified PostgreSQL INNER JOIN source columns and a single
bounded arithmetic expression are accepted. This parser does not execute SQL,
infer join output columns, or assign business meaning to calculations.
"""
from .canonical import name_at, symbol, word
from .canonical_scanner import scan
from .config import Limits
from .errors import LimitExceeded
from .lineage_projection import _identity_parts, _source_span


def _parse_table(tokens, at: int) -> tuple[list[str], str, int] | None:
    parts, pos=_identity_parts(tokens,at)
    if not parts or len(parts)>2:
        return None
    alias=parts[-1]
    if word(tokens,pos)=="AS":
        pos+=1
    if pos<len(tokens) and tokens[pos].kind in {"word","quoted"}:
        a,next_pos=_identity_parts(tokens,pos)
        if len(a)!=1:
            return None
        alias=a[0]
        pos=next_pos
    return parts,alias,pos


def _prove_table(project: dict, view: dict, inventory: dict[str,dict],
                 parts: list[str]) -> dict | None:
    candidates=[]
    for edge in project.get("edges",[]):
        if edge.get("source")!=view["id"] or edge.get("type")!="read":
            continue
        obj=inventory.get(edge.get("target"))
        if obj is None or obj.get("kind")!="table":
            continue
        identity=obj.get("identity")
        if not isinstance(identity,dict) or identity.get("name")!=parts[-1]:
            continue
        if len(parts)==2:
            if identity.get("namespace")!=parts[0]:
                continue
        elif identity.get("namespace")!=view["identity"].get("namespace"):
            continue
        candidates.append(obj)
    return candidates[0] if len(candidates)==1 else None


def _parse_ref(tokens, start: int, aliases: dict) -> tuple[dict,str,int] | None:
    names, pos=_identity_parts(tokens,start)
    if len(names)!=2 or names[0] not in aliases:
        return None
    table=aliases[names[0]]
    column_names={
        c["name"]["value"] for c in table.get("column_metadata",[])
        if isinstance(c.get("name"),dict) and isinstance(c["name"].get("value"),str)
    }
    if names[1] not in column_names:
        return None
    return table,names[1],pos


def qualified_view_projections(project: dict, view: dict, inventory: dict[str,dict]) -> list[dict]:
    """Only one or two explicitly resolved tables with fully verified grammar.

    Empty list means this entire query is outside the proven subset.
    """
    identity=view.get("identity")
    if (view.get("kind")!="view" or not isinstance(identity,dict)
            or identity.get("dialect")!="postgresql"):
        return []
    sql=view.get("sql")
    if not isinstance(sql,str) or len(sql)>(1<<20):
        return []
    try:
        statements=list(scan(sql,"postgresql",Limits(),None))
    except (LimitExceeded,RuntimeError,ValueError):
        return []
    if len(statements)!=1 or statements[0].issue:
        return []
    t=statements[0].tokens
    if len(t)<8 or word(t,0)!="CREATE" or word(t,1)!="VIEW":
        return []
    view_name,i=_identity_parts(t,2)
    if (not view_name or view_name[-1]!=identity.get("name")
            or len(view_name)>2
            or len(view_name)==2 and view_name[0]!=identity.get("namespace")
            or word(t,i)!="AS" or word(t,i+1)!="SELECT"):
        return []
    start=i+2
    locations=[j for j in range(start,len(t)) if word(t,j)=="FROM"]
    if len(locations)!=1:
        return []
    pivot=locations[0]
    if pivot<=start:
        return []
    left=_parse_table(t,pivot+1)
    if not left:
        return []
    parts,alias,after=left
    first=_prove_table(project,view,inventory,parts)
    if first is None:
        return []
    aliases={alias:first}
    joined=False
    if word(t,after)=="INNER":
        after+=1
    if word(t,after)=="JOIN":
        joined=True
        right=_parse_table(t,after+1)
        if not right:
            return []
        next_parts,next_alias,after=right
        second=_prove_table(project,view,inventory,next_parts)
        if second is None or next_alias in aliases:
            return []
        aliases[next_alias]=second
        if word(t,after)!="ON":
            return []
        a=_parse_ref(t,after+1,aliases)
        if not a or not symbol(t,a[2],"="):
            return []
        b=_parse_ref(t,a[2]+1,aliases)
        if not b or a[0]["id"]==b[0]["id"]:
            return []
        after=b[2]
    if symbol(t,after,";"):
        after+=1
    if after!=len(t):
        return []

    # In a JOIN, every used table must correspond to one unique recorded read
    # edge. Duplicate/extra edges or hidden sources invalidate the whole view.
    read=[e for e in project.get("edges",[])
          if e.get("source")==view["id"] and e.get("type")=="read"]
    if len(read)!=len(aliases) or {e.get("target") for e in read}!={v["id"] for v in aliases.values()}:
        return []

    selections=[]
    marker=start
    for index in range(start,pivot):
        if symbol(t,index,","):
            selections.append(t[marker:index])
            marker=index+1
    selections.append(t[marker:pivot])
    if not selections or len(selections)>100:
        return []
    result=[]
    names_seen=set()
    for expression in selections:
        if not expression or expression[0].kind not in {"word","quoted"}:
            return []
        ref=_parse_ref(expression,0,aliases)
        if not ref:
            # For single-table arithmetic we accept an unqualified source
            # column, but never where a join makes identity ambiguous.
            if joined:
                return []
            column_parts,pos=_identity_parts(expression,0)
            if len(column_parts)!=1:
                return []
            table=first
            columns={c["name"]["value"] for c in table.get("column_metadata",[])
                     if isinstance(c.get("name"),dict)}
            if column_parts[0] not in columns:
                return []
            source_column=column_parts[0]
        else:
            table,source_column,pos=ref
        arithmetic=False
        if (pos+1<len(expression) and expression[pos].kind=="punctuation"
                and expression[pos].text in {"+","-","*","/"}
                and expression[pos+1].kind=="word"
                and expression[pos+1].text.isascii()
                and expression[pos+1].text.isdigit()):
            arithmetic=True
            pos+=2
        if word(expression,pos)=="AS":
            pos+=1
        explicit=pos<len(expression)
        output_name=source_column
        if explicit:
            alias_parts,end=_identity_parts(expression,pos)
            if len(alias_parts)!=1 or end!=len(expression):
                return []
            output_name=alias_parts[0]
        if arithmetic and not explicit or output_name in names_seen:
            return []
        names_seen.add(output_name)
        if not joined and not arithmetic:
            # Existing direct projection parser owns that case.
            return []
        proof=_source_span(view,sql,expression[0].start,expression[-1].end)
        if proof is None:
            return []
        result.append({
            "source":view["id"],"output_column":output_name,
            "target":table["id"],"source_column":source_column,
            "lineage_level":"expression_dependency" if arithmetic else "join_direct_projection",
            "relation":"arithmetic_column_dependency" if arithmetic else "join_select_column",
            "evidence":proof,
        })
    return result

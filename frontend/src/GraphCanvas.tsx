import React, {useEffect, useMemo, useState} from 'react';

type Node={id:string;label:string;kind:string};
type Edge={id:string;source:string;target:string;type:string};
type Graph={center:string;nodes:Node[];edges:Edge[];omitted_nodes:number;omitted_edges:number};

/** A bounded spatial view with explicit keyboard and non-visual alternatives. */
export function GraphCanvas({graph,onSelect}:{
  graph:Graph;onSelect:(id:string)=>void;
}) {
  const [scale,setScale]=useState(1);
  const [offset,setOffset]=useState({x:0,y:0});
  const [drag,setDrag]=useState<{x:number;y:number}|null>(null);
  const positions=useMemo(()=>{
    const out=new Map<string,{x:number;y:number}>();
    out.set(graph.center,{x:480,y:240});
    const others=graph.nodes.filter(node=>node.id!==graph.center);
    others.forEach((node,index)=>{
      // Concentric rings keep dense graph neighborhoods bounded within a
      // fixed world viewport. Edges are informational, never invented.
      const ring=Math.floor(index/12);
      const inRing=index%12;
      const count=Math.min(12,others.length-ring*12);
      const angle=(2*Math.PI*inRing/count)-(Math.PI/2)+(ring%2?0.13:0);
      const radius=135+ring*115;
      out.set(node.id,{x:480+Math.cos(angle)*radius,
                        y:240+Math.sin(angle)*radius});
    });
    return out;
  },[graph]);
  useEffect(()=>{
    setScale(1);setOffset({x:0,y:0});setDrag(null);
  },[graph.center]);
  const zoom=(direction:number)=>setScale(value=>
    Math.min(2.5,Math.max(0.45,Math.round((value+direction)*100)/100)));
  const pan=(x:number,y:number)=>setOffset(value=>({x:value.x+x,y:value.y+y}));
  return <section className="graph-spatial" aria-label="Interactive spatial graph">
    <h3>Spatial dependency graph</h3>
    <p className="muted">Arrow direction: referencing object → dependency.
      Zoom and pan with the controls or drag the diagram. Press Tab and Enter
      to navigate individual nodes. The relationship lists below are an accessible alternative.</p>
    <div className="graph-spatial-tools" role="group" aria-label="Graph viewport controls">
      <button type="button" onClick={()=>zoom(.25)} aria-label="Zoom in graph">Zoom in</button>
      <button type="button" onClick={()=>zoom(-.25)} aria-label="Zoom out graph">Zoom out</button>
      <button type="button" onClick={()=>pan(-90,0)} aria-label="Pan graph left">Left</button>
      <button type="button" onClick={()=>pan(90,0)} aria-label="Pan graph right">Right</button>
      <button type="button" onClick={()=>pan(0,-70)} aria-label="Pan graph up">Up</button>
      <button type="button" onClick={()=>pan(0,70)} aria-label="Pan graph down">Down</button>
      <button type="button" onClick={()=>{setScale(1);setOffset({x:0,y:0});}}
        aria-label="Reset graph viewport">Reset</button>
      <span role="status" aria-live="polite">Zoom {Math.round(scale*100)}%</span>
    </div>
    <svg className="graph-spatial-svg" viewBox="0 0 960 480"
      role="group" aria-label={graph.nodes.length+' recorded objects and '+
        graph.edges.length+' recorded relationships in spatial neighborhood'}
      onPointerDown={event=>{
        if(event.target!==event.currentTarget) return;
        setDrag({x:event.clientX,y:event.clientY});
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={event=>{
        if(!drag)return;
        const bounding=event.currentTarget.getBoundingClientRect();
        const ratio=960/Math.max(1,bounding.width);
        pan((event.clientX-drag.x)*ratio,(event.clientY-drag.y)*ratio);
        setDrag({x:event.clientX,y:event.clientY});
      }}
      onPointerUp={()=>setDrag(null)}
      onPointerCancel={()=>setDrag(null)}>
      <defs>
        <marker id="datavion-graph-arrow" markerWidth="7" markerHeight="7"
          refX="6" refY="3" orient="auto">
          <path d="M0 0 L6 3 L0 6" fill="none" stroke="#6784b0" strokeWidth="1.5"/>
        </marker>
      </defs>
      <g transform={`translate(${offset.x} ${offset.y}) translate(480 240) scale(${scale}) translate(-480 -240)`}>
        {graph.edges.map(edge=>{
          const source=positions.get(edge.source),target=positions.get(edge.target);
          if(!source||!target)return null;
          if(edge.source===edge.target)
            return <path key={edge.id}
              d={`M${source.x-24} ${source.y-18} C${source.x-65} ${source.y-85} ${source.x+65} ${source.y-85} ${source.x+24} ${source.y-18}`}
              stroke="#6884af" strokeWidth="1.5" fill="none"
              markerEnd="url(#datavion-graph-arrow)"/>;
          return <line key={edge.id} x1={source.x} y1={source.y}
            x2={target.x} y2={target.y} stroke="#8195b3" strokeWidth="1.4"
            markerEnd="url(#datavion-graph-arrow)"/>;
        })}
        {graph.nodes.map(node=>{
          const position=positions.get(node.id);
          if(!position)return null;
          const focused=node.id===graph.center;
          return <g key={node.id} transform={`translate(${position.x} ${position.y})`}
            role="button" aria-label={'Map node '+node.label} tabIndex={0}
            onClick={()=>onSelect(node.id)}
            onKeyDown={event=>{
              if(event.key==='Enter'||event.key===' ') {
                event.preventDefault();onSelect(node.id);
              }
            }}>
            <title>{node.label+' ('+node.kind+')'}</title>
            <rect x="-53" y="-23" width="106" height="46" rx="10"
              className={focused?'graph-node-selected':'graph-node'}/>
            <text y="-4" textAnchor="middle" className="graph-node-label">
              {node.label.length>18?node.label.slice(0,15)+'…':node.label}</text>
            <text y="13" textAnchor="middle" className="graph-node-kind">{node.kind}</text>
          </g>;
        })}
      </g>
    </svg>
    {(graph.omitted_nodes>0||graph.omitted_edges>0)&&
      <p role="status">The spatial layout shows a bounded neighborhood:
        {' '}{graph.omitted_nodes} nodes and {graph.omitted_edges} edges omitted.</p>}
  </section>;
}

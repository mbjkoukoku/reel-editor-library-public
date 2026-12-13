import React from 'react';
import {AbsoluteFill} from 'remotion';
function Stars(){return <svg width="144" height="27" viewBox="0 0 120 22">{[0,1,2,3,4].map(i=><path key={i} transform={`translate(${i*24} 0)`} d="M11 1 L14 8 L22 8 L16 13 L18 21 L11 16 L4 21 L6 13 L0 8 L8 8 Z" fill="#e7a320"/>)}</svg>}
export default function Review({item}) {
 const p=item.props;
 return <AbsoluteFill style={{backgroundColor:'transparent'}}><div style={{width:p.layoutWidth,height:p.layoutHeight,transform:`scale(${600/p.layoutWidth},${360/p.layoutHeight})`,transformOrigin:'0 0',backgroundColor:'#fff',color:'#292929',padding:18,boxSizing:'border-box',fontFamily:p.font,display:'flex',flexDirection:'column',gap:7}}>
 <div style={{display:'flex',alignItems:'center',gap:10}}><div style={{width:34,height:34,borderRadius:17,backgroundColor:p.avatarColor,color:'#fff',display:'flex',alignItems:'center',justifyContent:'center',fontSize:22}}>{p.author.slice(0,1)}</div><div style={{fontSize:28,fontWeight:700}}>{p.author}</div></div>
 <div style={{display:'flex',alignItems:'center',gap:10}}><Stars/><div style={{fontSize:22,color:'#777'}}>{p.date}</div></div>
 <div style={{fontSize:p.bodySize,lineHeight:1.3,whiteSpace:'normal',overflowWrap:'break-word'}}>{p.excerpt.replace(/\n/g,'')}</div>
 <div style={{fontSize:20,color:'#777',marginTop:'auto'}}>Googleクチコミより一部抜粋</div>
 </div></AbsoluteFill>;
}

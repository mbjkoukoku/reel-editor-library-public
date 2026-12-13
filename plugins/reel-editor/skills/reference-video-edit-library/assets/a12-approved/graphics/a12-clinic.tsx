import React from 'react';
import {AbsoluteFill} from 'remotion';
export default function Clinic({item}) {
 const p=item.props;
 return <AbsoluteFill style={{backgroundColor:'transparent'}}>
 <div style={{position:'absolute',left:26,top:82,width:739,height:172,backgroundColor:'rgba(0,0,0,0.66)',padding:'14px 20px',boxSizing:'border-box',display:'flex',alignItems:'center'}}>
 <div style={{fontFamily:p.font,fontWeight:900,fontSize:p.size,color:p.color,lineHeight:1.12,whiteSpace:'pre',textShadow:'0 2px 3px #000'}}>{p.clinic}</div>
 </div>
 <div style={{position:'absolute',left:0,top:1787,width:1080,textAlign:'center',fontFamily:p.footerFont,fontSize:28,lineHeight:1.3,whiteSpace:'pre',color:p.color,textShadow:'0 1px 3px #000'}}>{p.caution}</div>
 </AbsoluteFill>;
}

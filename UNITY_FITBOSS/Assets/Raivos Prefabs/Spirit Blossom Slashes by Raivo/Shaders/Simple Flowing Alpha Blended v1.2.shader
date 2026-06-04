// Shader created with Shader Forge v1.42 
// Shader Forge (c) Freya Holmer - http://www.acegikmo.com/shaderforge/
// Enhanced by Antoine Guillon / Arkham Development - http://www.arkham-development.com/
// Note: Manually altering this data may prevent you from opening it in Shader Forge
/*SF_DATA;ver:1.42;sub:START;pass:START;ps:flbk:,iptp:0,cusa:False,bamd:0,cgin:,lico:1,lgpr:1,limd:0,spmd:1,trmd:0,grmd:0,uamb:True,mssp:True,bkdf:False,hqlp:False,rprd:False,enco:False,rmgx:True,imps:True,rpth:0,vtps:0,hqsc:True,nrmq:1,nrsp:0,vomd:0,spxs:False,tesm:0,olmd:1,culm:2,bsrc:3,bdst:7,dpts:2,wrdp:False,dith:0,atcv:False,rfrpo:False,rfrpn:Refraction,coma:15,ufog:False,aust:True,igpj:True,qofs:0,qpre:3,rntp:2,fgom:False,fgoc:True,fgod:False,fgor:False,fgmd:0,fgcr:0,fgcg:0,fgcb:0,fgca:1,fgde:0.01,fgrn:0,fgrf:300,stcl:False,atwp:False,stva:128,stmr:255,stmw:255,stcp:6,stps:0,stfa:0,stfz:0,ofsf:0,ofsu:0,f2p0:False,fnsp:True,fnfb:True,fsmp:False;n:type:ShaderForge.SFN_Final,id:4795,x:33415,y:32609,varname:node_4795,prsc:2|emission-8634-OUT,alpha-5472-OUT;n:type:ShaderForge.SFN_Tex2d,id:6074,x:32351,y:32648,ptovrint:False,ptlb:Main Texture,ptin:_MainTexture,varname:_MainTex,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,ntxv:0,isnm:False|UVIN-9280-OUT;n:type:ShaderForge.SFN_Multiply,id:2393,x:32663,y:32788,varname:node_2393,prsc:2|A-6074-RGB,B-2053-RGB;n:type:ShaderForge.SFN_VertexColor,id:2053,x:32351,y:32819,varname:node_2053,prsc:2;n:type:ShaderForge.SFN_Tex2d,id:1621,x:31750,y:32524,ptovrint:False,ptlb:Distortion,ptin:_Distortion,varname:node_1621,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,ntxv:0,isnm:False|UVIN-3618-OUT;n:type:ShaderForge.SFN_Slider,id:6471,x:31603,y:32409,ptovrint:False,ptlb:DIstortion Power,ptin:_DIstortionPower,varname:node_6471,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,min:0,cur:0,max:1;n:type:ShaderForge.SFN_Multiply,id:6673,x:31950,y:32475,varname:node_6673,prsc:2|A-1621-R,B-6471-OUT;n:type:ShaderForge.SFN_Time,id:1081,x:31078,y:32375,varname:node_1081,prsc:2;n:type:ShaderForge.SFN_Append,id:4067,x:31078,y:32523,varname:node_4067,prsc:2|A-1761-X,B-1761-Y;n:type:ShaderForge.SFN_Multiply,id:8213,x:31305,y:32523,varname:node_8213,prsc:2|A-1081-T,B-4067-OUT;n:type:ShaderForge.SFN_TexCoord,id:5315,x:31305,y:32365,varname:node_5315,prsc:2,uv:0,uaff:False;n:type:ShaderForge.SFN_Add,id:3618,x:31537,y:32523,varname:node_3618,prsc:2|A-5315-UVOUT,B-8213-OUT;n:type:ShaderForge.SFN_Vector4Property,id:1761,x:30870,y:32504,ptovrint:False,ptlb:Distortion Scroll,ptin:_DistortionScroll,varname:node_1761,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,v1:0,v2:0,v3:0,v4:0;n:type:ShaderForge.SFN_Multiply,id:5472,x:33215,y:32883,varname:node_5472,prsc:2|A-6074-A,B-2053-A,C-3085-A;n:type:ShaderForge.SFN_Multiply,id:8634,x:33215,y:32695,varname:node_8634,prsc:2|A-2393-OUT,B-3085-RGB,C-5765-OUT;n:type:ShaderForge.SFN_HsvToRgb,id:5765,x:32272,y:33345,varname:node_5765,prsc:2|H-3893-OUT,S-6314-OUT,V-647-OUT;n:type:ShaderForge.SFN_Slider,id:3893,x:31682,y:33240,ptovrint:False,ptlb:Hue,ptin:_Hue,varname:node_3893,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,min:0,cur:0,max:1;n:type:ShaderForge.SFN_Slider,id:6314,x:31682,y:33353,ptovrint:False,ptlb:Color Saturation,ptin:_ColorSaturation,varname:node_6314,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,min:0,cur:0,max:1;n:type:ShaderForge.SFN_Slider,id:647,x:31682,y:33463,ptovrint:False,ptlb:Power,ptin:_Power,varname:node_647,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,min:0,cur:1,max:50;n:type:ShaderForge.SFN_Tex2d,id:3085,x:32537,y:31434,ptovrint:False,ptlb:Mask Texture,ptin:_MaskTexture,varname:_MainTexture_copy,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,ntxv:0,isnm:False|UVIN-9685-OUT;n:type:ShaderForge.SFN_Tex2d,id:6748,x:31936,y:31310,ptovrint:False,ptlb:Mask Distortion,ptin:_MaskDistortion,varname:_Distortion_copy,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,ntxv:0,isnm:False|UVIN-5282-OUT;n:type:ShaderForge.SFN_Slider,id:9293,x:31789,y:31195,ptovrint:False,ptlb:Mask DIstortion Power,ptin:_MaskDIstortionPower,varname:_DIstortionPower_copy,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,min:0,cur:0,max:1;n:type:ShaderForge.SFN_Multiply,id:5164,x:32136,y:31261,varname:node_5164,prsc:2|A-6748-R,B-9293-OUT;n:type:ShaderForge.SFN_Add,id:9280,x:32128,y:32635,varname:node_9280,prsc:2|A-6673-OUT,B-6202-OUT;n:type:ShaderForge.SFN_Vector4Property,id:321,x:31071,y:32905,ptovrint:False,ptlb:Main Texture Scroll,ptin:_MainTextureScroll,varname:node_321,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,v1:0,v2:0,v3:0,v4:0;n:type:ShaderForge.SFN_Append,id:4152,x:31296,y:32939,varname:node_4152,prsc:2|A-321-X,B-321-Y;n:type:ShaderForge.SFN_Time,id:3814,x:31296,y:32805,varname:node_3814,prsc:2;n:type:ShaderForge.SFN_Multiply,id:8314,x:31500,y:32939,varname:node_8314,prsc:2|A-3814-T,B-4152-OUT;n:type:ShaderForge.SFN_TexCoord,id:7322,x:31500,y:32776,varname:node_7322,prsc:2,uv:0,uaff:False;n:type:ShaderForge.SFN_Add,id:6202,x:31736,y:32892,varname:node_6202,prsc:2|A-7322-UVOUT,B-8314-OUT;n:type:ShaderForge.SFN_Vector4Property,id:6374,x:31029,y:31279,ptovrint:False,ptlb:Mask Distortion Scroll,ptin:_MaskDistortionScroll,varname:node_6374,prsc:2,glob:False,taghide:False,taghdr:False,tagprd:False,tagnsco:False,tagnrm:False,v1:0,v2:0,v3:0,v4:0;n:type:ShaderForge.SFN_Append,id:9248,x:31236,y:31315,varname:node_9248,prsc:2|A-6374-X,B-6374-Y;n:type:ShaderForge.SFN_Time,id:681,x:31236,y:31185,varname:node_681,prsc:2;n:type:ShaderForge.SFN_Multiply,id:6839,x:31470,y:31325,varname:node_6839,prsc:2|A-681-T,B-9248-OUT;n:type:ShaderForge.SFN_TexCoord,id:8504,x:31470,y:31185,varname:node_8504,prsc:2,uv:0,uaff:False;n:type:ShaderForge.SFN_Add,id:5282,x:31708,y:31310,varname:node_5282,prsc:2|A-8504-UVOUT,B-6839-OUT;n:type:ShaderForge.SFN_TexCoord,id:7722,x:32136,y:31451,varname:node_7722,prsc:2,uv:0,uaff:False;n:type:ShaderForge.SFN_Add,id:9685,x:32337,y:31451,varname:node_9685,prsc:2|A-5164-OUT,B-7722-UVOUT;proporder:3893-6314-647-6074-321-1621-6471-1761-3085-6748-9293-6374;pass:END;sub:END;*/

Shader "RaivoVFX/Simple Flowing Alpha Blended v1.2" {
    Properties {
        _Hue ("Hue", Range(0, 1)) = 0
        _ColorSaturation ("Color Saturation", Range(0, 1)) = 0
        _Power ("Power", Range(0, 50)) = 1
        _MainTexture ("Main Texture", 2D) = "white" {}
        _MainTextureScroll ("Main Texture Scroll", Vector) = (0,0,0,0)
        _Distortion ("Distortion", 2D) = "white" {}
        _DIstortionPower ("DIstortion Power", Range(0, 1)) = 0
        _DistortionScroll ("Distortion Scroll", Vector) = (0,0,0,0)
        _MaskTexture ("Mask Texture", 2D) = "white" {}
        _MaskDistortion ("Mask Distortion", 2D) = "white" {}
        _MaskDIstortionPower ("Mask DIstortion Power", Range(0, 1)) = 0
        _MaskDistortionScroll ("Mask Distortion Scroll", Vector) = (0,0,0,0)
        [HideInInspector]_Cutoff ("Alpha cutoff", Range(0,1)) = 0.5
    }
    SubShader {
        Tags {
            "IgnoreProjector"="True"
            "Queue"="Transparent"
            "RenderType"="Transparent"
        }
        Pass {
            Name "FORWARD"
            Tags {
                "LightMode"="ForwardBase"
            }
            Blend SrcAlpha OneMinusSrcAlpha
            Cull Off
            ZWrite Off
            
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #ifndef UNITY_PASS_FORWARDBASE
            #define UNITY_PASS_FORWARDBASE
            #endif //UNITY_PASS_FORWARDBASE
            #include "UnityCG.cginc"
            #pragma multi_compile_fwdbase
            #pragma only_renderers d3d9 d3d11 glcore gles gles3 metal d3d11_9x xboxone ps4 psp2 n3ds wiiu switch vulkan 
            #pragma target 3.0
            uniform sampler2D _MainTexture; uniform float4 _MainTexture_ST;
            uniform sampler2D _Distortion; uniform float4 _Distortion_ST;
            uniform float _DIstortionPower;
            uniform float4 _DistortionScroll;
            uniform float _Hue;
            uniform float _ColorSaturation;
            uniform float _Power;
            uniform sampler2D _MaskTexture; uniform float4 _MaskTexture_ST;
            uniform sampler2D _MaskDistortion; uniform float4 _MaskDistortion_ST;
            uniform float _MaskDIstortionPower;
            uniform float4 _MainTextureScroll;
            uniform float4 _MaskDistortionScroll;
            struct VertexInput {
                float4 vertex : POSITION;
                float2 texcoord0 : TEXCOORD0;
                float4 vertexColor : COLOR;
            };
            struct VertexOutput {
                float4 pos : SV_POSITION;
                float2 uv0 : TEXCOORD0;
                float4 vertexColor : COLOR;
            };
            VertexOutput vert (VertexInput v) {
                VertexOutput o = (VertexOutput)0;
                o.uv0 = v.texcoord0;
                o.vertexColor = v.vertexColor;
                o.pos = UnityObjectToClipPos( v.vertex );
                return o;
            }
            float4 frag(VertexOutput i, float facing : VFACE) : COLOR {
                float isFrontFace = ( facing >= 0 ? 1 : 0 );
                float faceSign = ( facing >= 0 ? 1 : -1 );
////// Lighting:
////// Emissive:
                float4 node_1081 = _Time;
                float2 node_3618 = (i.uv0+(node_1081.g*float2(_DistortionScroll.r,_DistortionScroll.g)));
                float4 _Distortion_var = tex2D(_Distortion,TRANSFORM_TEX(node_3618, _Distortion));
                float4 node_3814 = _Time;
                float2 node_9280 = ((_Distortion_var.r*_DIstortionPower)+(i.uv0+(node_3814.g*float2(_MainTextureScroll.r,_MainTextureScroll.g))));
                float4 _MainTexture_var = tex2D(_MainTexture,TRANSFORM_TEX(node_9280, _MainTexture));
                float4 node_681 = _Time;
                float2 node_5282 = (i.uv0+(node_681.g*float2(_MaskDistortionScroll.r,_MaskDistortionScroll.g)));
                float4 _MaskDistortion_var = tex2D(_MaskDistortion,TRANSFORM_TEX(node_5282, _MaskDistortion));
                float2 node_9685 = ((_MaskDistortion_var.r*_MaskDIstortionPower)+i.uv0);
                float4 _MaskTexture_var = tex2D(_MaskTexture,TRANSFORM_TEX(node_9685, _MaskTexture));
                float3 emissive = ((_MainTexture_var.rgb*i.vertexColor.rgb)*_MaskTexture_var.rgb*(lerp(float3(1,1,1),saturate(3.0*abs(1.0-2.0*frac(_Hue+float3(0.0,-1.0/3.0,1.0/3.0)))-1),_ColorSaturation)*_Power));
                float3 finalColor = emissive;
                return fixed4(finalColor,(_MainTexture_var.a*i.vertexColor.a*_MaskTexture_var.a));
            }
            ENDCG
        }
    }
    CustomEditor "ShaderForgeMaterialInspector"
}

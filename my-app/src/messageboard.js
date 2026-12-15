import { useState, useEffect } from 'react';
import { Button, Modal, Input, message, Tag, Image } from 'antd';
import { LikeOutlined, LikeFilled, DeleteOutlined, ExclamationCircleFilled } from '@ant-design/icons';
import axios from 'axios';
import CollectionFrame from './components/CollectionFrame';
import ReaderHeader from './member/ReaderHeader';
import { memberApi } from './api/session';
import Composer, { EmojiButton as MyEmoji } from './board/Composer';
import './preview/Preview.css';
import './board/Board.css';

const { TextArea } = Input;
const uniPost = async (url, res) => (await axios.post(url, res)).data;

// 时间戳转化函数
function timetrans(date) {
    var date = new Date(date);//如果date为13位不需要乘1000
    var Y = date.getFullYear() + '-';
    var M = (date.getMonth() + 1 < 10 ? '0' + (date.getMonth() + 1) : date.getMonth() + 1) + '-';
    var D = (date.getDate() < 10 ? '0' + (date.getDate()) : date.getDate()) + ' ';
    var h = (date.getHours() < 10 ? '0' + date.getHours() : date.getHours()) + ':';
    var m = (date.getMinutes() < 10 ? '0' + date.getMinutes() : date.getMinutes()) + ':';
    var s = (date.getSeconds() < 10 ? '0' + date.getSeconds() : date.getSeconds());
    return Y + M + D + h + m + s;
}

function MessageBoard({ username }) {
    const [comments, setComments] = useState([]);
    const [revision, setRevision] = useState(0);
    const [notice, holder] = message.useMessage();

    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        memberApi.get('/mbcommentdata', { signal }).then(({ data }) => {
            if (!signal.aborted) setComments(data);
        }).catch(() => {
            if (!signal.aborted) notice.error('留言加载失败，请稍后重试');
        });
        return () => controller.abort();
    }, [revision, notice]);

    function published() {
        notice.success('发布成功');
        setRevision(n => n + 1);
    }

    return (
        <>
            {holder}
            <header className="preview-hero board-hero">
                <div className="library-width library-copy">
                    <h1>读者留言<span aria-hidden="true">書簡</span></h1>
                    <p>推荐一本好书，或说说你对图书馆的建议。</p>
                </div>
            </header>
            <div className="library-width board-layout">
                <div className="board-main">
                    <Composer username={username} onPublished={published} />
                    <section aria-labelledby="board-title">
                        <h2 id="board-title">全部留言</h2>
                        <MyComment item={comments} comments={comments} setComments={setComments}/>
                    </section>
                </div>
                <aside className="board-side" aria-label="留言板信息">
                    <section className="board-panel">
                        <h2>留言须知</h2>
                        <p>欢迎分享阅读感受。推荐新书时，请写明书名和作者。</p>
                    </section>
                </aside>
            </div>
        </>
    );
}

// 评论组件
const MyComment = (props)=>{

    let items = props.item

    let comments = props.comments
    let setComments = props.setComments

    // console.log(items)

    return(
        <>
            {
                items.map((item) => {
                    if (item.settop == 1) {
                        return (
                            <BaseComemnt item={item} key={item.id} keyid={item.id} comments={comments} setComments={setComments} />
                        )
                    }
                })
            }
            {
                items.map((item)=>{
                    if(item.settop==1){
                        return ;
                    }
                    return(
                        <BaseComemnt item={item} key={item.id} keyid={item.id} comments={comments} setComments={setComments} />
                    )
                })
            }
        </>
    )
}

const { confirm } = Modal;

const BaseComemnt = (props)=>{

    let it = props.item
    // console.log(it)
    let settop = it.settop

    let comments = props.comments
    let setComments = props.setComments
    let keyid = props.keyid

    const admin = window.localStorage.getItem('admin')
    const [isAdmin, setAdmin] = useState(admin)

    const [state,setState] = useState(it)
    // console.log(state)
    const [click, setClick] = useState(false)

    const [content,setContent] = useState('')

    const [replystate,setReplyState] = useState(false)
    const [replyclick,setReplyClick] = useState(false)

    const [topstate,setTopState]=useState(settop)

    const [messageApi, contextHolder] = message.useMessage();

    const handlelikeclick = async() => {
        setClick(!click)
        // 状态非立即改变
        const likeurl = 'http://127.0.0.1:5000/mbcommentlike'
        let sendobject;
        if(click){
            setState({ ...state, likeNum: state.likeNum - 1 })
            sendobject = {
                type:'unlike',
                id: keyid
            }
            const res1 = await uniPost(likeurl, sendobject)
            messageApi.open({
                type: 'success',
                content: '取消点赞成功！',
            });
        }else{
            setState({ ...state, likeNum: state.likeNum + 1 })
            sendobject = {
                type: 'like',
                id: keyid
            }
            const res1 = await uniPost(likeurl, sendobject)
            messageApi.open({
                type: 'success',
                content: '点赞成功！',
            });
        }
        
    }

    const onChange = (e) => {
        // console.log('Change:', e.target.value);
        setContent(e.target.value)
    };

    // 提交评论
    const handleClick = async()=>{
        
        // console.log(comments)
        
        const self = window.localStorage.getItem('loggedUser')
        const newcomment = {
            id: state.child.length+1,
            commentId: keyid,
            fromId: self,
            content: content,
            createTime: new Date().getTime(),
        }
        // console.log(newcomment)

        let newco = { ...state ,child:[...state.child,newcomment]}
        // console.log(newco)
        // 转变思路，直接改变当前组件状态，不去改变上级状态
        setState(newco)

        setReplyState(false)
        setContent('')
        setReplyClick(false)

        // 发送至后端
        const send = { ...newcomment, type: 'child' }
        const url = 'http://127.0.0.1:5000/addmbcomment'
        const res1 = await uniPost(url, send)

        messageApi.open({
            type: 'success',
            content: '发布成功！',
        });
    }

    const handlereplyclick = ()=>{
        setReplyState(!replystate)

        setReplyClick(!replyclick)
    }

    const delurl = 'http://127.0.0.1:5000/deletembcomment'

    const handleparentdelete =()=>{
        
        confirm({
            title: '提示',
            icon: <ExclamationCircleFilled />,
            content: '确定删除吗？',
            okText: '确定',
            cancelText: '取消',
            async onOk() {
                // 发送至后端
                const send = {
                    type: 'parent',
                    id: state.id,
                    createTime: String(state.createTime),
                    fromId:state.fromId,
                }
                // console.log(send)
                const res1 = await uniPost(delurl, send)

                // 本地状态置空实现删除
                setState({
                    fromId: '',
                    createTime: '',
                    content: '',
                    likeNum: 0,
                    child: []
                })

                messageApi.open({
                    type: 'success',
                    content: '删除成功！',
                });
            },
            onCancel() {
            },
        }); 
    }

    const handlechilddelete = (id)=>{
        const filtergroup = state.child.filter((item)=>item.id!=id)
        const filterchild = state.child.filter((item) => item.id == id)
        confirm({
            title: '提示',
            icon: <ExclamationCircleFilled />,
            content: '确定删除吗？',
            okText: '确定',
            cancelText: '取消',
            async onOk() {
                setState({ ...state, child: filtergroup })

                // 发送至后端
                const send = {
                    type: 'child',
                    createTime: String(filterchild[0].createTime),
                    fromId: filterchild[0].fromId,
                }
                // console.log(send)
                const res1 = await uniPost(delurl, send)

                messageApi.open({
                    type: 'success',
                    content: '删除成功！',
                });
            },
            onCancel() {
            },
        });
    }

    const handlesettop = async ()=>{
        const settopurl = 'http://127.0.0.1:5000/settopmbcomment'
        // console.log(topstate)
        // 此时状态为没有置顶
        if (topstate == 0){
            
            const newstate = { ...state, settop: 1 }
            // console.log(newstate)
            const filtercomments = comments.filter((item) => item.id != newstate.id)
            // console.log(filtercomments)
            setComments([...filtercomments, newstate])

            // 发送至后端
            const send = {
                id: state.id,
                fromId: state.fromId,
                // 数据类型需统一为字符串，不然后端无法识别
                createTime: String(state.createTime),
                settop:1
            }
            // console.log(send)
            const res1 = await uniPost(settopurl, send)
            // console.log(res1)

            message.success({ content: '置顶成功！' })

        } else if (topstate==1)
        {//此时为已置顶，需要取消
            const newstate = { ...state, settop: 0 }
            const filtercomments = comments.filter((item) => item.id != newstate.id)
            setComments([...filtercomments, newstate])

            // 发送至后端
            const send = {
                id: state.id,
                fromId: state.fromId,
                createTime: String(state.createTime),
                settop: 0
            }
            // console.log(send)
            const res1 = await uniPost(settopurl, send)
            
            message.success({ content: '取消置顶成功！' })

            setTimeout(() => { window.location.reload() }, 2000)
        }
        
    }

    return (
        <>
            {contextHolder}
        <div className='parentcomment'>
            {
                    state.fromId &&
            <>
                <span className='parentusr'>{state.fromId + ' 说'}</span><span className='parenttime'>{timetrans(Number(state.createTime))}</span>
                {
                    isAdmin && <span className='settop' onClick={handlesettop}>{topstate==1?'取消置顶':'置顶'}</span>
                }
                <div className='parentcontent'>
                    <NewContent content={state.content}/>
                </div>
                <div>
                    <span className='likeicon' onClick={handlelikeclick}>
                        {click ? <LikeFilled /> : <LikeOutlined />}
                    </span>
                    {state.likeNum}
                    <span className='parentreply' onClick={handlereplyclick}>{replyclick ?'取消':'回复'}</span>
                    {
                        isAdmin&&<span className='parentdelete' onClick={handleparentdelete}>{<DeleteOutlined/>}</span>
                    }
                </div>
            </>
            }
            <div className='commentreply' style={{display:replystate?'block':'none'}}>
                <TextArea showCount maxLength={100} autoSize={{
                    minRows: 3,
                    maxRows: 5,
                }} className="mbinput" value={content} onChange={onChange}/>
                <MyEmoji text={content} setText={setContent} />
                <Button type='primary' className='mbbutton' htmlType="submit" onClick={handleClick}>提交</Button>
            </div>
            {
                state.child && state.child.map((item) => {
                    // console.log(item)
                    return (
                        <div className='childcomment' key={item.id}>
                            <span className='childusr'>{item.fromId}</span><span className='childtime'>{timetrans(Number(item.createTime))}</span>
                            {
                                isAdmin&&<span className='childdelete' onClick={() => { handlechilddelete(item.id)}}>{<DeleteOutlined />}</span>
                            }
                            <div className='childcontent'>{item.content}</div>
                        </div>
                    )
                })
            }
            {
                (state.fromId && topstate)?<div><Tag color="magenta">置顶评论</Tag></div>:<></>
            }
            {
                    state.fromId && <hr className="hr-edge-weak"></hr>
            }
        </div>
        </>
    )
}


const NewContent = (props) => {

    const content = props.content

    console.log(content)

    const imgTagStart = '[img]';
    const imgTagEnd = '[/img]';
    const imgIndexStart = content.indexOf(imgTagStart);
    // console.log(imgIndexStart)
    const imgIndexEnd = content.indexOf(imgTagEnd);
    const imgSrc = content.slice(imgIndexStart + imgTagStart.length, imgIndexEnd);
    const textBeforeImg = content.slice(0, imgIndexStart);
    const textAfterImg = content.slice(imgIndexEnd + imgTagEnd.length);

    return (
        imgIndexStart==-1?
        <>
            {content}
        </>
        :
        <>
            {textBeforeImg}
            <div>
                <Image src={'http://127.0.0.1:5000/mbimages/' + imgSrc} width={200}/>
            </div>
            {textAfterImg}
        </>
    )
}

export default function BoardPage() {
    const username = localStorage.getItem('loggedUser');
    return (
        <CollectionFrame header={<ReaderHeader />}>
            <MessageBoard key={username} username={username} />
        </CollectionFrame>
    );
}

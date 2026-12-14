import React, { useState, useEffect } from 'react';
import { Button, Form, Input, Typography, List, Skeleton, message } from 'antd';

import axios from 'axios'
import CollectionFrame from './components/CollectionFrame';
import ReaderHeader from './member/ReaderHeader';

import { EditOutlined, SafetyOutlined } from '@ant-design/icons';
import ReadingStats from './profile/ReadingStats';
import ChangePassword from './profile/ChangePassword';
import EditProfile from './profile/EditProfile';
import ProfileDetails from './profile/ProfileDetails';
import './profile/Profile.css';
import Identity from './profile/Identity';

const { TextArea } = Input;
const { Title} = Typography;

const baseUrl = 'http://127.0.0.1:5000/selfdata'

const Self = ()=>{
    const [info, setInfo] = useState({});
    const [dialog, setDialog] = useState(null);
    const [notice, holder] = message.useMessage();

    // 获取用户信息
    const self = window.localStorage.getItem('loggedUser')
    const admin = localStorage.getItem('admin') === 'true';
    const res = {"username":self}
    useEffect(() => {
        // console.log('self info')
        axios.get(baseUrl,{
            params:res
        }).then(response => {
            const data = response.data
            // console.log(data)
            setInfo(data)
            // console.log('info',data)
        })
    }, [])
    //只在第一次渲染时运行

    return(
        <>
            {holder}
            <Identity username={self} intro={info.intro} admin={admin}>
                <button className="preview-action primary" disabled={!info.username} onClick={() => setDialog('edit')}>
                    <EditOutlined aria-hidden="true" />编辑资料
                </button>
                <button className="preview-action" onClick={() => setDialog('password')}>
                    <SafetyOutlined aria-hidden="true" />账号安全
                </button>
            </Identity>
            <ChangePassword username={self} admin={admin} open={dialog === 'password'}
                onClose={() => setDialog(null)} onSaved={() => notice.success('密码已修改')} />
            <EditProfile info={info} open={dialog === 'edit'} onClose={() => setDialog(null)}
                onSaved={data => { setInfo(data); notice.success('资料已更新'); }} />
            <div className="library-width study-content">
                <ReadingStats username={self} />
                <div className="study-stack">
                    <ProfileDetails info={info}>
                        <button className="study-link" disabled={!info.username} onClick={() => setDialog('edit')}>
                            <EditOutlined aria-hidden="true" />编辑
                        </button>
                    </ProfileDetails>
                    <IdeaRelease />
                </div>
            </div>
        </>
    );
}
// 想法发布
const IdeaRelease = ()=>{
    const [ideaText,setIdeaText] = useState('')
    const [ideaList, setIdeaList] = useState([])

    const [messageApi, contextHolder] = message.useMessage();

    const onChange = (e) => {
        // console.log('Change:', e.target.value);
        setIdeaText(e.target.value)
    };

    const addideaUrl = 'http://127.0.0.1:5000/addidea'
    // 登录post函数
    const uniPost = async res => {
        const response = await axios.post(addideaUrl, res)
        // console.log('response.data:',response.data)
        return response.data
    }

    const onFinish = async()=>{
        const self = window.localStorage.getItem('loggedUser')
        const newValue = {
            username: self,
            text: ideaText,
        }
        setIdeaList([newValue, ...ideaList])
        setIdeaText('')
        // console.log([newValue, ...ideaList])

        // 发送新想法至服务器
        const res1 = await uniPost(newValue)
        // console.log('addidea:', res1)
        messageApi.open({
            type: 'success',
            content: '发布成功！',
        });
    }

    const delideaUrl = 'http://127.0.0.1:5000/delideas'
    // 登录post函数
    const delPost = async res => {
        const response = await axios.post(delideaUrl, res)
        // console.log('response.data:',response.data)
        return response.data
    }

    const handleDel = async()=>{
        setIdeaList([])
        const self = window.localStorage.getItem('loggedUser')
        const res = await delPost({username:self})
        // console.log('delidea:', res)
        messageApi.open({
            type: 'success',
            content: '删除成功！',
        });
    }

    // 获取用户信息
    const self = window.localStorage.getItem('loggedUser')
    const res = { "username": self }
    const ideaUrl = 'http://127.0.0.1:5000/selfidea'
    useEffect(() => {
        // console.log('idea info')
        axios.get(ideaUrl, {
            params: res
        }).then(response => {
            const data = response.data
            setIdeaList(data)
            // console.log('ideainfo:', data)
        })
    }, [])
    //只在第一次渲染时运行

    return(
        <>
            {contextHolder}
            <Form
                name="basic"
                labelCol={{
                    span: 8,
                }}
                wrapperCol={{
                    span: 16,
                }}
                initialValues={{
                    remember: true,
                }}
                autoComplete="off"
                onFinish={onFinish}
            >
                <Form.Item>
                    <Title level={4}>个人座右铭</Title>
                </Form.Item>
                
                <TextArea showCount maxLength={100} onChange={onChange} autoSize={{
                    minRows: 3,
                    maxRows: 5,
                }} className="ideainput" value={ideaText}/>
                <br/>
                <Form.Item>
                    <Button type='primary' className='ideabutton' htmlType="submit">提交</Button>
                </Form.Item>
            </Form>
            <Button onClick={handleDel}>全部删除</Button>
            <List
                className="idealist"
                itemLayout="horizontal"
                dataSource={ideaList}
                renderItem={(item) => (
                    <List.Item>
                        <Skeleton avatar title={false} loading={item.loading} active>
                            <List.Item.Meta
                                title={<a href="">{item.username+' '}说</a>}
                                description={item.text}
                            />
                        </Skeleton>
                    </List.Item>
                )}
            />
        </>
    )
}


export default function PersonalCenter() {
    return (
        <CollectionFrame header={<ReaderHeader />}>
            <Self />
        </CollectionFrame>
    );
}

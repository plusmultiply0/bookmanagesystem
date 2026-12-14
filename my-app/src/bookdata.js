import { Button, Descriptions, Modal, Space, message, notification } from 'antd';
import { useState, useEffect } from 'react';
import { useOutletContext } from 'react-router-dom';
import axios from 'axios';
import Catalog from './preview/Catalog';

export function BookList() {
    const { renderActions, username, personal } = useOutletContext();
    return <Catalog renderActions={renderActions} username={username} personal={personal} />;
}

// 信息审核和个性推荐页面仍使用原有操作组件。
const Detail = (props)=>{
    let detail = props.data

    const [isModalOpen, setIsModalOpen] = useState(false);

    const showModal = () => {
        setIsModalOpen(true);
    };
    const handleOk = () => {
        setIsModalOpen(false);
    };
    const handleCancel = () => {
        setIsModalOpen(false);
    };
    return(
        <>
            <Button type="primary" onClick={showModal}>
                详情
            </Button>
            <Modal open={isModalOpen} onOk={handleOk} onCancel={handleCancel} okText="确认" cancelText="取消">
                <Descriptions title="图书详细信息" bordered>
                    <Descriptions.Item label="图书名称" span={2}>{detail.name}</Descriptions.Item>
                    <Descriptions.Item label="图书作者">{detail.author}</Descriptions.Item>
                    <Descriptions.Item label="出版社" span={2}>{detail.publish}</Descriptions.Item>
                    <Descriptions.Item label="ISBN">{detail.isbn}</Descriptions.Item>
                    <Descriptions.Item label="价格" span={2}>{detail.price}元</Descriptions.Item>
                    <Descriptions.Item label="剩余数量">{detail.number}</Descriptions.Item>
                    <Descriptions.Item label="内容简介" span={3}>{detail.intro}</Descriptions.Item>
                    <Descriptions.Item label="出版日期">{detail.pubdate}</Descriptions.Item>
                    <Descriptions.Item label="类别">{detail.type}</Descriptions.Item>
                </Descriptions>
            </Modal>
        </>
    )
}


// 通用post函数
const uniPost = async (url, res) => {
    const response = await axios.post(url, res)
    // console.log('response.data:',response.data)
    return response.data
}

const Borrow = (props)=>{
    const data = props.data
    const tag = props.tag

    const [isBorrow,setBorrow] = useState(true);
    const [api, contextHolder] = notification.useNotification();
    const [defaultData,setDefaultData] = useState([])

    const openNotificationWithIcon = (type) => {
        api[type]({
            message: '通知信息：',
            description:isBorrow?'借阅成功！':'借阅失败！',
        });
    };
    const openNotificationWithIconTwice = (type) => {
        api[type]({
            message: '通知信息：',
            description: '借阅失败！库存数量不足！',
        });
    };
    const openNotificationWithIconDefault = (type) => {
        api[type]({
            message: '通知信息：',
            description: '借阅失败！请先缴纳罚金并还书！',
        });
    };

    // 获取设置时间的函数
    function zeroFill(i) {
        if (i >= 0 && i <= 9) {
            return "0" + i;
        } else {
            return i;
        }
    }
    function getCurrentTime(more) {

        if(!more){
            var date = new Date();//当前时间
            var month = zeroFill(date.getMonth() + 1);//月
            var day = zeroFill(date.getDate());//日
            //当前时间
            var curTime = date.getFullYear() + "-" + month + "-" + day
        }else{
            var date = new Date();//当前时间
            var month = zeroFill(date.getMonth() + 2);//月
            let year = date.getFullYear()
            let day = zeroFill(date.getDate());//日
            if(month>12){
                year = date.getFullYear()+1
                month = zeroFill(1)
            }
            var curTime = year + "-" + month + "-" + day
        }
        return curTime;
    }

    const handleCilck = async()=>{
        const self = window.localStorage.getItem('loggedUser')
        const newValue = {
            borrowusr: self,
            name: data.name,
            borrownum:1,
            borrowdate:getCurrentTime(false),
            shouldreturndate: getCurrentTime(true),
            timestamp: new Date().getTime()
        }
        // console.log(newValue)
        const zero = data.number
        if(zero==0){
            openNotificationWithIconTwice('error')
            return;
        }
        // 前端判断是否存在超期和罚款未缴纳
        if (defaultData.length > 0) {
            openNotificationWithIconDefault('error')
            return;
        }
        //
        const res1 = await uniPost('http://127.0.0.1:5000/toborrow', newValue)
        // console.log('res1', res1)

        openNotificationWithIcon(isBorrow ? 'success' : 'error')

        if(tag){
            setTimeout(() => { window.location.reload() }, 2000)
        }
    }
    // 预先获取违约数据，裁定能否借书
    useEffect(() => {
        const res = {
            username: window.localStorage.getItem('loggedUser'),
        }
        let datadefault;
        axios.get('http://127.0.0.1:5000/defaultdata', {
            params: res
        }).then(response => {
            datadefault = response.data

            // 计算是否超期
            const nowtime = new Date().getTime()

            datadefault = datadefault.map(item => {
                // 判断是否还书
                let diff;
                // 已还书，根据归还日期进行计算；否则根据当天日期计算
                if (item.returntimestamp) {
                    diff = item.returntimestamp - item.borrowtimestamp
                } else {
                    diff = nowtime - item.borrowtimestamp
                }
                const diffdays = Math.round(diff / 3600 / 1000 / 24) - 31

                return { overduedays: diffdays, ...item }
            })
            // 超期，包含缴纳和未缴纳罚款，以及是否归还图书的
            datadefault = datadefault.filter(item => item.overduedays > 0)

            // 过滤掉归还图书的
            // 未还书分为缴纳和未缴纳罚款
            datadefault = datadefault.filter(item => item.isreturnbook==0)

            setDefaultData(datadefault)
        })
    }, [])

    return(
        <>
            {contextHolder}
            <Space>
                <Button onClick={handleCilck}>借阅</Button>
            </Space>
        </>
    )
}

const Collect = (props)=>{
    const data = props.data

    const [isCollect,setCollect]=useState(false)
    const [messageApi, contextHolder] = message.useMessage();

    const info = async() => {

        const self = window.localStorage.getItem('loggedUser')
        const newValue = {
            username:self,
            isbn:data.isbn,
            isCollect
        }
        // console.log(newValue)

        setCollect(!isCollect)

        const res1 = await uniPost('http://127.0.0.1:5000/tocollect',newValue)

        // console.log('res1',res1)
        // 这里状态滞后更新，非取反isCollect为真实状态
        messageApi.info(!isCollect ? '收藏成功！' : '取消成功！')
        // console.log(data.isbn)
        // console.log(isCollect)
    };

    return (
        <>
            {contextHolder}
            <Button type="primary" onClick={info} ghost>
                {isCollect ? '取消收藏' :'收藏'}
            </Button>
        </>
    );
}

export { Detail, Borrow, Collect };

import { LockOutlined, UserOutlined, ReadOutlined, SafetyCertificateOutlined } from '@ant-design/icons';
import { Alert, Button, Form, Input, Radio, Statistic, message } from 'antd';
import axios from 'axios';
import { useState, useRef, useEffect } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { baseURL } from './api/books';
import { saveChat } from './api/chat';
import SliderCaptcha from 'rc-slider-captcha';
import createPuzzle from 'create-puzzle';
import DemoImage from './images/captcha2.jpg';

const { Countdown } = Statistic;

export default function LoginForm() {
    const [pending, setPending] = useState(false);
    const [isAlertShow, setAlertShow] = useState(false)
    const [islogged,setlogged] = useState(false)

    const [visible, setVisible] = useState(false);
    const [duration, setDuration] = useState(0);
    const [result,setResult] = useState(false);
    const [captchaAlert,setCaptchaAlert] = useState(false);

    const isLock = window.localStorage.getItem('lockoutTime')
    // console.log(isLock - Date.now())

    const [failattempt,setFailAttempt]=useState(0);
    const [locked, setLocked] = useState(isLock?true:false);
    const [remainingTime, setRemainingTime] = useState(isLock - Date.now())
    const [lockTime, setLockTime] = useState(parseInt(isLock));
    // console.log(lockTime)
    const [messageApi, contextHolder] = message.useMessage();

    const actionRef = useRef();


    const onFinish = async (values) => {

        try{

            if (!result){
                setCaptchaAlert(true);
                setTimeout(() => { setCaptchaAlert(false) }, 2000)
                return;
            }

            if(failattempt>1){

                if (actionRef.current) {
                    actionRef.current.refresh();
                    setVisible(false);
                    setResult(false)
                }

                const time = 31 * 1000
                messageApi.open({
                    type: 'error',
                    content: `您已被锁定，请在${time/1000-1}秒后重试！`,
                });

                setLocked(true)

                const lockoutTime = Date.now() + time; // 锁定5分钟
                localStorage.setItem('lockoutTime', lockoutTime);
                setLockTime(lockoutTime)

                setRemainingTime(time)
                return;
            }

            setPending(true);
            const { data: res1 } = await axios.post(baseURL + '/login', values, { timeout: 15000 });


            setlogged(true)
            saveChat(null)
            window.localStorage.setItem('loggedToken', res1.access_token)
            window.localStorage.setItem('loggedUser',values.username)
            if (values.isAdmin){
                window.localStorage.setItem('admin', true)
            }else{
                window.localStorage.removeItem('admin')
            }
        } catch (exception){


            setAlertShow(true)

            if (actionRef.current) {
                actionRef.current.refresh();
                setVisible(false);
                setResult(false)
            }

            const trytime = failattempt + 1

            messageApi.open({
                type: 'warning',
                content: `登录错误！累计3次，账号会被锁定，已累计${trytime}次！`,
            });

            setFailAttempt(trytime)


            setTimeout(()=>{setAlertShow(false)},3000)
        } finally {
            setPending(false);
        }
    };

    const offsetXRef = useRef(0);

    const waitTime = ()=>{
        return new Promise((resolve) => {
            setTimeout(() => {
                resolve();
            }, 1000);
        });
    }

    useEffect(() => {
        const interval = setInterval(() => {

            const newtime = remainingTime - 1000
            const locktimeto = window.localStorage.getItem('lockoutTime')

            if (locktimeto && newtime <=0) {
                setLocked(false);
                setFailAttempt(0);
                localStorage.removeItem('lockoutTime');
                setRemainingTime(0)
            } else if (locktimeto && newtime>0){
                setRemainingTime(newtime)

            }
        }, 1000);
        return () => clearInterval(interval);
    }, [remainingTime]);


    if (islogged) return <Navigate to="/home/bookList" replace />;

    return (
        <Form
            name="normal_login"
            className="loginform"
            layout="vertical"
            requiredMark={false}
            initialValues={{ isAdmin: false }}
            disabled={pending}
            onFinish={onFinish}
        >
            <h1 className="auth-title">欢迎回来</h1>
            <Form.Item name="isAdmin" className="auth-role">
                <Radio.Group aria-label="登录身份">
                    <Radio.Button value={false}><ReadOutlined /> 读者登录</Radio.Button>
                    <Radio.Button value={true}><SafetyCertificateOutlined /> 管理员登录</Radio.Button>
                </Radio.Group>
            </Form.Item>
            <Form.Item
                name="username"
                label="用户名"
                rules={[{ required: true, whitespace: true, message: '请输入用户名' }]}
            >
                <Input prefix={<UserOutlined />} placeholder="请输入用户名" autoComplete="username" />
            </Form.Item>
            <Form.Item
                name="password"
                label="密码"
                rules={[{ required: true, message: '请输入密码' }]}
            >
                <Input.Password prefix={<LockOutlined />} placeholder="请输入密码" autoComplete="current-password" />
            </Form.Item>
            <Form.Item>
                <SliderCaptcha
                    request={() =>
                        createPuzzle(DemoImage).then(async (res) => {
                            offsetXRef.current = res.x;
                            await waitTime();
                            return {
                                bgUrl: res.bgUrl,
                                puzzleUrl: res.puzzleUrl
                            };
                        })
                    }
                    onVerify={async (data) => {
                        await waitTime();
                        // console.log(data);
                        if (data.x >= offsetXRef.current - 5 && data.x < offsetXRef.current + 5) {
                            setDuration(data.duration);
                            setVisible(true);
                            await waitTime();
                            setResult(true);
                            offsetXRef.current = 0
                            return Promise.resolve();
                        }
                        return Promise.reject();
                    }}
                    bgSize={{
                        width: 250,
                        height: 110
                    }}
                    mode="float"
                    limitErrorCount={3}
                    jigsawContent={
                        visible && (
                            <div className={"successTip"}>
                                {Number((duration / 1000).toFixed(2))}秒内完成，打败了98%用户
                            </div>
                        )
                    }
                    actionRef={actionRef}
                />
            </Form.Item>
            {contextHolder}
            {isAlertShow && <Alert type="error" message="用户名或密码错误" showIcon />}
            {captchaAlert && <Alert type="error" message="请先完成滑块验证" showIcon />}
            {locked && <Countdown title="锁定倒计时" value={lockTime} />}
            <Button className="auth-submit" block type="primary" htmlType="submit" disabled={locked} loading={pending}>
                登录
            </Button>
            <p className="auth-alternate">还没有读者账号？ <Link to="/register">立即注册</Link></p>
        </Form>
    );
}

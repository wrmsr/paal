.text
.balign 16
rand:
	endbr64
	xorl %eax, %eax
	ret
/* end function rand */

.text
.balign 16
chk:
	endbr64
	cmpl $1, %ecx
	setz %al
	movzbl %al, %eax
	testl %edx, %edx
	setz %cl
	movzbl %cl, %ecx
	andl %ecx, %eax
	xorl $1, %eax
	ret
/* end function chk */

.text
.balign 16
.globl main
main:
	endbr64
	pushq %rbp
	movq %rsp, %rbp
	subq $16, %rsp
	movl $1, -8(%rbp)
	movl $0, -4(%rbp)
	subq $32, %rsp
	callq rand
	subq $-32, %rsp
	subq $32, %rsp
	xorl %edx, %edx
	movl $1, %ecx
	callq chk
	subq $-32, %rsp
	leave
	ret
/* end function main */


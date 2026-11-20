.text
.balign 16
.globl one
one:
	hint	#34
	str	x1, [x0]
	lsr	w0, w1, #16
	mov	w0, w0
	sxth	x0, w0
	ret
.type one, @function
.size one, .-one
/* end function one */

.text
.balign 16
.globl two
two:
	hint	#34
	mov	x2, x1
	str	x2, [x0]
	lsr	w0, w2, #8
	mov	w0, w0
	sxth	x0, w0
	lsr	w1, w0, #8
	and	w1, w1, #255
	lsr	w2, w2, #16
	and	w2, w2, #65280
	orr	w1, w1, w2
	mov	w1, w1
	sxth	x1, w1
	eor	x0, x0, x1
	ret
.type two, @function
.size two, .-two
/* end function two */

.text
.balign 16
.globl three
three:
	hint	#34
	str	x1, [x0]
	add	x0, x0, #1
	strh	w2, [x0]
	lsr	w0, w2, #8
	and	w0, w0, #255
	lsr	w1, w1, #16
	and	w1, w1, #65280
	orr	w0, w0, w1
	mov	w0, w0
	ret
.type three, @function
.size three, .-three
/* end function three */

.text
.balign 16
.globl four
four:
	hint	#34
	mov	x3, x1
	mov	x1, x0
	str	x3, [x1]
	lsr	w0, w3, #8
	mov	w0, w0
	sxth	x0, w0
	strb	w2, [x1, #4]
	lsl	w1, w2, #16
	and	w1, w1, #16711680
	lsr	x2, x0, #8
	and	w2, w2, #255
	lsr	x3, x3, #16
	and	w3, w3, #4278255360
	orr	w2, w2, w3
	orr	w1, w1, w2
	mov	w1, w1
	add	x0, x0, x1
	ret
.type four, @function
.size four, .-four
/* end function four */

.section .note.GNU-stack,"",@progbits

.text
.balign 16
test:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t1, 100
	li t0, 0
	mv t3, t0
.L2:
	li t0, 1
	subw t3, t0, t3
	li t0, 10
	bnez t3, .L5
.L3:
	li t2, 1
	subw t2, t0, t2
	beqz t0, .L2
	mv t0, t2
	j .L3
.L5:
	li t0, 10
	subw t1, t1, t0
	bnez t1, .L2
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type test, @function
.size test, .-test
/* end function test */

.section .note.GNU-stack,"",@progbits
